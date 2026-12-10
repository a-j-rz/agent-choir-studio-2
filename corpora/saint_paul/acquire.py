"""Verify the seven pinned KJV letters and retain only the verse text, verse by verse."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import Ledger, contamination, nc, unique  # noqa: E402

BASE = Path('corpora/saint_paul')
# (Gutenberg number, book number, unit id, label, pin, END line, verses per chapter, last verse's last line)
LETTERS = [
    (8045, 45, 'romans', 'Romans', 'bdedb137872a6c32462da06abd6e7133cc2f3ee0c9ca808a3196e399db0508cc', 1517,
     [32, 29, 31, 25, 21, 23, 25, 39, 33, 21, 36, 21, 14, 23, 33, 27], 1509),
    (8046, 46, '1-corinthians', '1 Corinthians', '68a8c1665fa4922537bdf993644ffa8dda587c21cda325319db4c57eab047c80', 1488,
     [31, 16, 23, 21, 13, 20, 40, 13, 27, 33, 34, 31, 13, 40, 58, 24], 1480),
    (8047, 47, '2-corinthians', '2 Corinthians', '9e38955f7198d8b96d3cc4a87ea786cfd2568dd3d126692414b7bb2b9a4ff1ac', 945,
     [24, 17, 18, 18, 21, 18, 16, 24, 15, 18, 33, 21, 14], 937),
    (8048, 48, 'galatians', 'Galatians', '3cb4626c5f8e49d1a7491b76f7552512aded97299f76d917cc2746f44ab065d2', 538,
     [24, 21, 29, 31, 26, 18], 530),
    (8050, 50, 'philippians', 'Philippians', '8daac39e542afd606b88133bf764cd23fde0103a4e15ab1cc2697cae14b8ae7a', 392,
     [30, 30, 21, 23], 384),
    (8052, 52, '1-thessalonians', '1 Thessalonians', 'd2f41b6efda13477a16767b93397e26bd46b61ad39c1d7e951667ebdb0d0084f', 340,
     [10, 20, 13, 18, 28], 332),
    (8057, 57, 'philemon', 'Philemon', '63946bf3e13156366bc1797f0633bf20e8d9cbca2e93ab032a95f43062d5c998', 121,
     [25], 113),
]
CHAPTERS = [16, 16, 13, 6, 4, 5, 1]
VERSES = [433, 437, 257, 149, 104, 89, 25]
PRODUCER = ['This eBook was produced by David Widger',
            "with the help of Derek Andrew's text from January 1992",
            'and the work of Bryan Taylor in November 2002.']
REF = re.compile(r'(\d{2}):(\d{3}):(\d{3}) ')
CONT = re.compile(r' {11}\S')
TERMS = ['Project Gutenberg', 'eBook', 'Widger', 'Derek Andrew', 'Bryan Taylor']
PATTERNS = [r'\d{2}:\d{3}:\d{3}', r'(?m)^Book \d{2}']


def require(ok, message):
    if not ok:
        raise ValueError(message)


def strip_source(s, letter):
    number, book, unit_id, label, pin, end_line, per_chapter, last_line = letter
    ledger = Ledger(s)
    start, end = envelope(s)
    require([ledger.line(start), ledger.line(end)] == [27, end_line], f'{unit_id}: envelope lines')
    ledger.add(0, start, 'envelope')
    ledger.add(end, len(s), 'envelope')
    # Front matter, each boundary by exact marker and line.
    credit = []
    for k, text in enumerate(PRODUCER):
        x = unique(s, '\n' + text + '\n', start, end) + 1
        require(ledger.line(x) == 32 + k, f'{unit_id}: producer credit line {ledger.line(x)}')
        credit.append((x, x + len(text)))
    book_text = f'Book {book}        {label}'
    bx = unique(s, '\n' + book_text + '\n', start, end) + 1
    require(ledger.line(bx) == 40, f'{unit_id}: book line {ledger.line(bx)}')
    first = unique(s, f'\n{book}:001:001 ', start, end) + 1
    require(ledger.line(first) == 42, f'{unit_id}: first verse line {ledger.line(first)}')
    for x, y in credit:
        ledger.add(x, y, 'producer_credit')
    ledger.add(bx, bx + len(book_text), 'book_line')
    for x, y in [(start, credit[0][0]), (credit[-1][1], bx), (bx + len(book_text), first)]:
        require(not s[x:y].strip(), f'{unit_id}: unexpected text in front matter at line {ledger.line(x)}')
        ledger.add(x, y, 'blank_front_back')
    # The verse region: reference lines, 11-space continuations, one blank line between verses.
    rows = []; x = first
    for t in s[first:end].split('\n'):
        rows.append((x, x + len(t), t)); x += len(t) + 1
    verses = []; blanks = 0; pending = []
    for x, y, t in rows:
        m = REF.match(t)
        if m:
            require(not verses or blanks == 1, f'{unit_id}: {blanks} blank lines before line {ledger.line(x)}')
            require(int(m[1]) == book, f'{unit_id}: book number at line {ledger.line(x)}')
            ledger.add(x, x + len(m[0]), 'verse_reference')
            verses.append(dict(chapter=int(m[2]), verse=int(m[3]), lines=[ledger.line(x)] * 2,
                               parts=[t[len(m[0]):]], end=y))
            blanks = 0
        elif CONT.match(t):
            require(verses and blanks == 0, f'{unit_id}: stray continuation at line {ledger.line(x)}')
            verses[-1]['parts'].append(t.strip()); verses[-1]['lines'][1] = ledger.line(x); verses[-1]['end'] = y
        elif not t.strip():
            blanks += 1
        else:
            pending.append(dict(status='PENDING', line=ledger.line(x), text=t))
    require(verses[-1]['lines'][1] == last_line, f'{unit_id}: last verse ends at line {verses[-1]["lines"][1]}')
    last_end = verses[-1]['end']
    require(not s[last_end:end].strip(), f'{unit_id}: text after the last verse')
    ledger.add(last_end, end, 'blank_front_back')
    # Counts and consecutive references.
    chapters = Counter(v['chapter'] for v in verses)
    require(len(chapters) == len(per_chapter), f'{unit_id}: chapter count {len(chapters)}')
    require(len(verses) == sum(per_chapter), f'{unit_id}: verse count {len(verses)}')
    require([chapters[c] for c in sorted(chapters)] == per_chapter, f'{unit_id}: verses per chapter')
    expected = [(c + 1, v + 1) for c, n in enumerate(per_chapter) for v in range(n)]
    require([(v['chapter'], v['verse']) for v in verses] == expected, f'{unit_id}: references not consecutive')
    ledger.check_overlap()
    for v in verses:
        v['text'] = ' '.join(v.pop('parts')); del v['end']
        require(v['text'] and not v['text'][0].isspace(), f'{unit_id}: empty verse {v["chapter"]}:{v["verse"]}')
    body = '\n\n'.join(v['text'] for v in verses)
    # Conservation: inside the envelope, and over the whole source.
    counts = Counter(r['category'] for _, _, r in ledger); chars = Counter()
    for _, _, r in ledger:
        chars[r['category']] += r['non_whitespace_chars']
    inside = [(x, y, r) for x, y, r in ledger if start <= x < y <= end]
    stripped = sum(r['non_whitespace_chars'] for _, _, r in inside)
    diff = nc(s[start:end]) - nc(body) - stripped
    require(diff == 0, f'{unit_id}: conservation {diff}')
    cursor = start; complement = []
    for x, y, _ in inside:
        complement.append(s[cursor:x]); cursor = y
    complement.append(s[cursor:end])
    nonwhite = lambda t: ''.join(c for c in t if not c.isspace())
    require(nonwhite(''.join(complement)) == nonwhite(body), f'{unit_id}: retained character sequence changed')
    full_stripped = sum(chars.values())
    full_diff = nc(s) - nc(body) - full_stripped
    require(full_diff == 0, f'{unit_id}: whole-source conservation {full_diff}')
    bad = contamination(body, TERMS) + [p for p in PATTERNS if re.search(p, body)]
    require(not bad, f'{unit_id}: contamination {bad}')
    require('[[' not in body, f'{unit_id}: reserved structural marker in text')
    clean = '\n\n'.join([f'[[unit {unit_id} | {label}]]'] +
                        [f'[[verse {v["chapter"]}:{v["verse"]}]] {v["text"]}' for v in verses]) + '\n'
    report = dict(
        gutenberg_number=number, source_sha256=pin, unit_id=unit_id, label=label,
        envelope_lines=[27, end_line], verse_region_lines=[42, last_line],
        chapter_count=len(chapters), verse_count=len(verses),
        verses_per_chapter={str(c): chapters[c] for c in sorted(chapters)},
        verse_locators=[{k: v[k] for k in ('chapter', 'verse', 'lines')} for v in verses],
        pending=pending,
        ledger_counts=dict(counts), ledger_non_whitespace_chars=dict(chars),
        stripped_spans=[r for _, _, r in ledger],
        conservation=dict(source_non_whitespace_chars=nc(s[start:end]), clean_non_whitespace_chars=nc(body),
                          stripped_non_whitespace_chars=stripped, difference=diff,
                          structural_non_whitespace_chars=nc(clean) - nc(body)),
        whole_source_conservation=dict(source_non_whitespace_chars=nc(s), clean_non_whitespace_chars=nc(body),
                                       stripped_non_whitespace_chars=full_stripped, difference=full_diff),
        retained_character_sequence_passed=True,
        contamination=dict(passed=True, counts={t: body.count(t) for t in TERMS} |
                           {p: len(re.findall(p, body)) for p in PATTERNS}),
        word_count=len(body.split()), clean_sha256=hashlib.sha256(clean.encode()).hexdigest())
    return clean, report


def main():
    manifest = json.loads((BASE / 'manifest.json').read_text(encoding='utf-8'))
    results = []
    for letter in LETTERS:
        number, pin = letter[0], letter[4]
        path = BASE / f'data/raw/pg{number}.txt'
        s = load_pinned(path, pin, BASE / 'fetch.sh')
        require(b'\r\n' in path.read_bytes() and '\r' not in s, f'pg{number}: expected CRLF source')
        results.append(strip_source(s, letter))
    reports = [r for _, r in results]
    require([r['chapter_count'] for r in reports] == CHAPTERS, 'Chapter counts')
    require([r['verse_count'] for r in reports] == VERSES, 'Verse counts')
    require(sum(r['ledger_counts']['verse_reference'] for r in reports) == 1494, 'Verse reference total')
    require(all(r['ledger_counts']['producer_credit'] == 3 and r['ledger_counts']['book_line'] == 1 and
                r['ledger_counts']['envelope'] == 2 for r in reports), 'Per-file ledger counts')
    pins = {p['gutenberg_number']: p['sha256'] for p in manifest['source_provenance']}
    require(pins == {l[0]: l[4] for l in LETTERS}, 'Manifest pins')
    expected = [f'pg{r["gutenberg_number"]}: {k}: {v} spans' for r in reports for k, v in r['ledger_counts'].items()]
    require(manifest['exclusions'] == expected, f'Manifest exclusions: {expected}')
    dest = BASE / 'data/clean'; dest.mkdir(parents=True, exist_ok=True)
    for clean, r in results:
        (dest / f'{r["unit_id"]}.txt').write_bytes(clean.encode('utf-8'))
    report = dict(schema_version=1, letters={r['unit_id']: r for r in reports},
                  totals=dict(chapters=sum(CHAPTERS), verses=sum(VERSES),
                              words=sum(r['word_count'] for r in reports),
                              pending=sum(len(r['pending']) for r in reports)))
    (BASE / 'data/strip_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    for r in reports:
        print(f'{r["unit_id"]}: pg{r["gutenberg_number"]} {r["source_sha256"][:12]}… chapters {r["chapter_count"]}, '
              f'verses {r["verse_count"]}, words {r["word_count"]}; ledger {r["ledger_counts"]}; '
              f'conservation {r["conservation"]["source_non_whitespace_chars"]} = {r["conservation"]["clean_non_whitespace_chars"]} '
              f'+ {r["conservation"]["stripped_non_whitespace_chars"]} (diff {r["conservation"]["difference"]}); '
              f'whole source {r["whole_source_conservation"]["source_non_whitespace_chars"]} = '
              f'{r["whole_source_conservation"]["clean_non_whitespace_chars"]} + '
              f'{r["whole_source_conservation"]["stripped_non_whitespace_chars"]} (diff {r["whole_source_conservation"]["difference"]}); '
              f'pending {len(r["pending"])}; clean {r["clean_sha256"][:12]}…')
    print(f'Totals: {report["totals"]}')


if __name__ == '__main__':
    main()
