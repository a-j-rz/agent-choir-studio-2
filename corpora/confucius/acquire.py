"""Verify pinned Legge Analects and retain only the translation of Books I–XX."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import Ledger, contamination, nc, unique  # noqa: E402

BASE = Path('corpora/confucius')
PIN = 'a42433a069290280b52f13cd5832a74aa6ecd6cd4e881fa572ccb34e92e5807a'
ROMANS = 'I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX'.split()
# Chapters per book, counted by position (Legge's printed numerals slip in five books).
CHAPTERS = [16,24,26,26,27,28,37,21,30,18,25,24,30,47,41,14,26,11,25,3]
PARAGRAPH_NUMBERS = 537
HEADING_FORMS = {'CHAP. N.': 495, 'CHAP N.': 2, 'CHAP. N': 1, 'CHAPTER N.': 1}
UNINDENTED_HEADINGS = [118, 130]
# (book, position, printed numeral) wherever the printed numeral is not the position.
NUMERAL_SLIPS = [('II',18,'XVII'),('III',18,'XVII'),('III',23,'XXXII'),('V',8,'VII'),('IX',23,'XXV'),('XIV',47,'XLVI')]
PARAGRAPH_SLIPS = [('XIII',20,[1,3,3,4]),('XVII',5,[2,3])]
# Words broken across a printed line: layout, not Legge's (Fix 12). (LF line, left as printed,
# right on the next text line, expected rule.) The rule is decided by a lookup over the books' own
# lines: 1, the hyphenated form occurs elsewhere on one line: keep the hyphen; 2, else the form
# without the hyphen occurs elsewhere: drop it (ledgered as line_end_hyphen); 3, else keep it.
# Either way the two sides join with no space.
LINE_END_HYPHENS = [(328,'well-','defined',3),(629,'Tsze-','wan',3),(736,'Tsze-',"ch'ien",1),(1077,'ill-','governed',1),
                    (1460,'adminis-','trative','E1 (exception)'),(1613,'Kung-','hsi',1),(2110,'Kung-','shu',1),(2150,'family-','minister',3),
                    (2484,'Music-','master',1),(2870,'thrice-','repeated',3),(2979,'Po-','kwo',3),(2997,'Tsze-','chang',1)]
# Exact-marker exceptions that override the rule (Fix 13): join with no hyphen and no space.
HYPHEN_EXCEPTIONS = {1460: ('E1', 'adminis-', 'trative', "a printer's break in an ordinary English word; the rule's fallback would keep it")}
KEPT_COUNTS = {'(': 13, 'Confucius': 74, "K'ung": 5, 'Chung-ni': 6}
TERMS = ['Project Gutenberg','digitizer','Legge','CHINESE CLASSICS','CHAP','CHAPTER','BOOK ','Ver.12','*END*','prolegomena']
BOOK = re.compile(r'BOOK ([IVXL]+)\.\s+(\S.*)')
CHAP = re.compile(r'(\s*)((CHAPTER|CHAP)(\.?) ([IVXL]+)(\.?))(\s+)(\S.*)')
NUMBER = re.compile(r'(\s*)(\d+)\.(?=\s)')
ROMAN_VALUES = {'I': 1, 'V': 5, 'X': 10, 'L': 50}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def flat(text):
    return ' '.join(text.split())


def roman(numeral):
    total = 0
    for i, ch in enumerate(numeral):
        v = ROMAN_VALUES[ch]
        total += -v if i + 1 < len(numeral) and ROMAN_VALUES[numeral[i + 1]] > v else v
    return total


def strip_source(s):
    ledger = Ledger(s)
    start, end = envelope(s)

    def add(x, y, cat):
        # Structural rules select the span. Verify its literal marker exactly once, widening
        # to surrounding exact text when the marker repeats (e.g. "CHAP. II."), never an index.
        left, right = x, y
        while True:
            marker = s[left:right]
            if s.find(marker) == left and s.find(marker, left + 1) == -1:
                break
            left = max(0, left - 80); right = min(len(s), right + 80)
        require(unique(s, marker) + x - left == x, f'Marker mismatch LF line {ledger.line(x)}')
        ledger.add(x, y, cat)
        record = ledger.entries[-1][2]
        record['exact_anchor_sha256'] = hashlib.sha256(marker.encode('utf-8')).hexdigest()
        record['anchor_context_chars'] = [x - left, right - y]

    # Front matter between START and BOOK I, each boundary by exact marker.
    artefact = 'Ver.12.12.00*END*'
    art = unique(s, '\n' + artefact + '\n', start, end) + 1
    note_head, note_tail = 'A note from the digitizer', 'along with this English translation in other Project Gutenberg files.'
    note_a = unique(s, '\n' + note_head + '\n', start, end) + 1
    note_b = unique(s, '\n' + note_tail + '\n', start, end) + 1 + len(note_tail)
    title_head, title_tail = 'THE CHINESE CLASSICS', 'THE DOCTRINE OF THE MEAN'
    title_a = unique(s, '\n' + title_head + '\n', start, end) + 1
    title_b = unique(s, '\n' + title_tail + '\n', start, end) + 1 + len(title_tail)
    half_title = 'CONFUCIAN ANALECTS.'
    half_a = unique(s, '\n' + half_title + '\nBOOK I.  HSIO R.\n', start, end) + 1
    books_a = half_a + len(half_title) + 1
    last_line = "know men.'"
    last_b = unique(s, '\n' + last_line + '\n', start, end) + 1 + len(last_line)
    require(not s[last_b:end].strip(), 'Text after the last chapter')
    boundaries = [ledger.line(p) for p in (start, art, note_a, note_b - 1, title_a, title_b - 1, half_a, books_a, last_b - 1, end)]
    require(boundaries == [27, 28, 33, 42, 47, 59, 64, 65, 3212, 3220], f'Boundary lines {boundaries}')
    require(not s[start:books_a].replace(artefact, '').replace(s[note_a:note_b], '').replace(s[title_a:title_b], '').replace(half_title, '').strip(),
            'Unclassified front matter')
    for x, y, cat in [(0, start, 'envelope'), (art, art + len(artefact), 'transcriber_artefact'),
                      (note_a, note_b, 'digitizer_note'), (title_a, title_b, 'title_page'),
                      (half_a, half_a + len(half_title), 'title_page'), (end, len(s), 'envelope')]:
        add(x, y, cat)

    # Line-end hyphens: each word's rule, by lookup over the books' lines. A search line by line
    # never sees the broken occurrence itself, which spans two lines.
    book_lines = s[books_a:last_b].split('\n')
    def occurrences(form):
        rx = re.compile(r"(?<![\w'-])" + re.escape(form) + r"(?![\w'-])")
        return sum(len(rx.findall(l)) for l in book_lines)
    breaks = {}
    for line, left, right, expected_rule in LINE_END_HYPHENS:
        hyphenated, joined = occurrences(left + right), occurrences(left[:-1] + right)
        rule = 1 if hyphenated else 2 if joined else 3
        reason = None
        if line in HYPHEN_EXCEPTIONS:
            eid, e_left, e_right, reason = HYPHEN_EXCEPTIONS[line]
            at = unique(s, '\n' + e_left + '\n', books_a, last_b) + 1
            after = re.compile(r'\n\s*' + re.escape(e_right) + r"(?![\w'])").match(s, at + len(e_left))
            require((e_left, e_right) == (left, right) and ledger.line(at) == line and after is not None,
                    f'{eid}: marker mismatch at LF line {line}')
            rule = f'{eid} (exception)'
        require(rule == expected_rule, f'Line-end hyphen LF line {line} ({left}{right}): rule {rule}, expected {expected_rule}')
        breaks[line] = dict(left=left, right=right, rule=rule, remove=rule == 2 or reason is not None, reason=reason,
                            hyphenated_elsewhere=hyphenated, joined_elsewhere=joined)

    # The books: one unit per BOOK heading; chapters by position; Legge's numbers stripped.
    rows = [(books_a + m.start(), books_a + m.end() - 1, m[0][:-1]) for m in re.finditer(r'[^\n]*\n', s[books_a:end])]
    units = []; forms = Counter(); unindented = []; slips = []; para_slips = []; page_breaks = []
    numbers = 0; blank = False; previous = None; kept_lines = []

    def new_paragraph(chapter, x, y, text, number):
        if number is not None:
            chapter['paragraph_numbers'].append(number)
        chapter['paragraphs'].append([(ledger.line(x), text)])
        kept_lines.append((ledger.line(x), text))

    for x, y, t in rows:
        line = ledger.line(x)
        if not t.strip():
            blank = True; continue
        m = BOOK.fullmatch(t)
        if m:
            require(len(units) < 20 and m[1] == ROMANS[len(units)], f'Book order LF line {line}')
            add(x, y, 'book_heading')
            units.append(dict(roman=m[1], title=m[2], label=f'Book {m[1]} ({m[2]})', heading_line=line, chapters=[]))
            blank = False; previous = (line, t); continue
        require(bool(units), f'Text before BOOK I, LF line {line}')
        u = units[-1]
        m = CHAP.fullmatch(t)
        if m:
            indent, token = m[1], m[2]
            form = f'{m[3]}{m[4]} N{m[6]}'; forms[form] += 1
            if not indent: unindented.append(line)
            position = len(u['chapters']) + 1
            add(x + len(indent), x + len(indent) + len(token), 'chapter_heading')
            chapter = dict(position=position, printed=m[5], line=line, form=form, paragraph_numbers=[], paragraphs=[])
            u['chapters'].append(chapter)
            if roman(m[5]) != position: slips.append((u['roman'], position, m[5]))
            rest_at = x + len(indent) + len(token) + len(m[7]); rest = m[8]
            n = NUMBER.match(rest)
            if n:
                add(rest_at, rest_at + n.end(), 'paragraph_number'); numbers += 1
                new_paragraph(chapter, x, y, rest[n.end():], int(n[2]))
            else:
                new_paragraph(chapter, x, y, rest, None)
            blank = False; previous = (line, t); continue
        require(bool(u['chapters']), f'Text before the first chapter of Book {u["roman"]}, LF line {line}')
        chapter = u['chapters'][-1]
        n = NUMBER.match(t)
        if n:
            require(bool(n[1]), f'Unindented paragraph number LF line {line}')
            add(x + len(n[1]), x + n.end(), 'paragraph_number'); numbers += 1
            new_paragraph(chapter, x, y, t[n.end():], int(n[2]))
            blank = False; previous = (line, t); continue
        require(not t[0].isspace(), f'Unclassified indented line LF line {line}')
        if blank:
            # A blank line not followed by a heading or a paragraph number: the digitizer's page break.
            page_breaks.append(dict(before_line=previous[0], after_line=line, before=previous[1].strip(), after=t.strip()))
        chapter['paragraphs'][-1].append((line, t)); kept_lines.append((line, t))
        blank = False; previous = (line, t)

    require([u['roman'] for u in units] == ROMANS, 'Book sequence')
    require([len(u['chapters']) for u in units] == CHAPTERS, f'Chapter counts: {[(u["roman"], len(u["chapters"])) for u in units]}')
    require(dict(forms) == HEADING_FORMS, f'Heading forms: {dict(forms)}')
    require(unindented == UNINDENTED_HEADINGS, f'Unindented headings: {unindented}')
    require(slips == NUMERAL_SLIPS, f'Chapter numeral slips: {slips}')
    require(numbers == PARAGRAPH_NUMBERS, f'Paragraph numbers: {numbers}')
    for u in units:
        for c in u['chapters']:
            seq = c['paragraph_numbers']
            if seq and seq != list(range(1, len(seq) + 1)):
                para_slips.append((u['roman'], c['position'], seq))
    require(para_slips == PARAGRAPH_SLIPS, f'Paragraph-number slips: {para_slips}')
    hyphens = [ledger.line(r[0]) for r in rows if re.search(r'[A-Za-z]-$', r[2])]
    require(hyphens == [h[0] for h in LINE_END_HYPHENS], f'Line-end hyphens: {hyphens}')
    row_at = {ledger.line(x): (x, y) for x, y, _ in rows}
    for line, b in breaks.items():
        if b['remove']:
            x, y = row_at[line]; require(s[y - 1] == '-', f'Line-end hyphen LF line {line}')
            add(y - 1, y, 'line_end_hyphen')
    ledger.check_overlap()

    # A paragraph's lines join with a space, except a broken word, which joins with none.
    rejoined = []
    def join(fragments):
        out = ''
        for k, (line, text) in enumerate(fragments):
            b = breaks.get(fragments[k - 1][0]) if k else None
            if b:
                require(out.endswith(b['left']) and re.match(re.escape(b['right']) + r"(?![\w'])", text.lstrip()),
                        f'Line-end hyphen marker LF line {fragments[k - 1][0]}')
                if b['remove']: out = out[:-1]  # the ledger holds the removed hyphen
                out += text.lstrip(); rejoined.append(fragments[k - 1][0])
            else:
                out += ' ' + text
        return flat(out)

    # Chapters are separated by a blank line; a chapter's paragraphs by a single newline.
    for u in units:
        for c in u['chapters']:
            paragraphs = [join(p) for p in c['paragraphs']]
            require(all(paragraphs), f'Empty paragraph {u["roman"]}.{c["position"]}')
            c['text'] = '\n'.join(paragraphs)
            c['word_count'] = len(c['text'].split())
    body = '\n\n'.join(c['text'] for u in units for c in u['chapters'])
    require(rejoined == list(breaks), f'Line-end hyphens rejoined: {rejoined}')

    counts = Counter(r['category'] for _, _, r in ledger); chars = Counter()
    for _, _, r in ledger: chars[r['category']] += r['non_whitespace_chars']
    # Zero removed hyphens is a census result, not an omitted category.
    counts.setdefault('line_end_hyphen', 0); chars.setdefault('line_end_hyphen', 0)
    removed = sum(b['remove'] for b in breaks.values())
    expected = dict(envelope=2, transcriber_artefact=1, digitizer_note=1, title_page=2, book_heading=20, chapter_heading=499, paragraph_number=537, line_end_hyphen=removed)
    require(dict(counts) == expected, f'Ledger counts: {dict(counts)}')
    inside = [(x, y, r) for x, y, r in ledger if books_a <= x < y <= end]
    stripped = sum(r['non_whitespace_chars'] for _, _, r in inside)
    diff = nc(s[books_a:end]) - nc(body) - stripped
    require(diff == 0, f'Conservation {diff}')
    cursor = books_a; complement = []
    for x, y, _ in inside: complement.append(s[cursor:x]); cursor = y
    complement.append(s[cursor:end])
    nonwhite = lambda t: ''.join(c for c in t if not c.isspace())
    require(nonwhite(''.join(complement)) == nonwhite(body), 'Retained character sequence changed')
    full_stripped = sum(chars.values())
    full_difference = nc(s) - nc(body) - full_stripped
    require(full_difference == 0, f'Whole-source conservation {full_difference}')
    hits = {term: [line for line, text in kept_lines if term in text] for term in TERMS}
    bad = contamination(body, TERMS); require(not bad, f'Contamination: {[(t, hits[t]) for t in bad]}')
    kept = {k: flat(body).count(k) for k in KEPT_COUNTS}
    require(kept == KEPT_COUNTS, f'Kept text counts: {kept}')
    require('[[' not in body and ']]' not in body, 'Reserved structural marker in translation')

    output = []; unit_report = []
    for u in units:
        output.append(f'[[unit {u["roman"]} | {u["title"]}]]')
        for c in u['chapters']:
            output.append(f'[[chapter {c["position"]}]] ' + c['text'])
        unit_report.append(dict(roman=u['roman'], title=u['title'], label=u['label'], heading_line=u['heading_line'],
                                chapter_count=len(u['chapters']), word_count=sum(c['word_count'] for c in u['chapters']),
                                chapters=[{k: c[k] for k in ('position', 'printed', 'line', 'form', 'paragraph_numbers', 'word_count')} for c in u['chapters']]))
    clean = '\n\n'.join(output) + '\n'
    shortest = sorted(page_breaks, key=lambda p: (min(len(p['before']), len(p['after'])), p['before_line']))[:5]
    defects = ([dict(id=f'N{i}', status='PENDING', kind='chapter_numeral_slip', book=b, position=p, printed=r) for i, (b, p, r) in enumerate(NUMERAL_SLIPS, 1)]
               + [dict(id=f'P{i}', status='PENDING', kind='paragraph_number_slip', book=b, position=p, sequence=q) for i, (b, p, q) in enumerate(PARAGRAPH_SLIPS, 1)]
               + [dict(id=f'H{i}', status='rejoined', kind='line_end_hyphen', lf_line=n, before=f"{b['left']} / {b['right']}",
                       after=(b['left'][:-1] if b['remove'] else b['left']) + b['right'], rule=b['rule'], reason=b['reason'],
                       hyphenated_elsewhere=b['hyphenated_elsewhere'], joined_elsewhere=b['joined_elsewhere'])
                  for i, (n, b) in enumerate(breaks.items(), 1)])
    report = dict(schema_version=1, source_sha256=PIN, envelope_lines=[27, 3220], books_region_lines=[65, 3212],
                  units=unit_report, chapter_count=sum(CHAPTERS), heading_forms=dict(forms), unindented_heading_lines=unindented,
                  chapter_numeral_slips=[dict(book=b, position=p, printed=r) for b, p, r in slips],
                  paragraph_number_count=numbers, paragraph_number_slips=[dict(book=b, position=p, sequence=q) for b, p, q in para_slips],
                  page_break_count=len(page_breaks), page_breaks_shortest_5=shortest, page_breaks=page_breaks,
                  source_defects=defects, kept_text_counts=kept,
                  ledger_counts=dict(counts), ledger_non_whitespace_chars=dict(chars), stripped_spans=[r for _, _, r in ledger],
                  whole_source_conservation=dict(source_non_whitespace_chars=nc(s), clean_non_whitespace_chars=nc(body), stripped_non_whitespace_chars=full_stripped, difference=full_difference),
                  conservation=dict(source_non_whitespace_chars=nc(s[books_a:end]), clean_non_whitespace_chars=nc(body), stripped_non_whitespace_chars=stripped, difference=diff, structural_non_whitespace_chars=nc(clean) - nc(body)),
                  retained_character_sequence_passed=True,
                  contamination=dict(passed=True, counts={t: body.count(t) for t in TERMS}, lines=hits),
                  word_count=len(body.split()), clean_sha256=hashlib.sha256(clean.encode()).hexdigest())
    return clean, report


def main():
    path = BASE/'data/raw/pg3330.txt'; s = load_pinned(path, PIN, BASE/'fetch.sh')
    require(path.stat().st_size == 191689, 'Raw byte count')
    require(b'\r\n' in path.read_bytes() and '\r' not in s, 'Expected CRLF source')
    clean, report = strip_source(s)
    manifest = json.loads((BASE/'manifest.json').read_text(encoding='utf-8'))
    require(manifest['source_provenance'][0]['sha256'] == PIN, 'Manifest pin')
    require(manifest['exclusions'] == [f'pg3330: {k}: {v} spans' for k, v in report['ledger_counts'].items()], 'Manifest exclusions')
    dest = BASE/'data/clean'; dest.mkdir(parents=True, exist_ok=True)
    (dest/'analects.txt').write_bytes(clean.encode('utf-8'))
    (BASE/'data/strip_report.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    print(f'Source SHA-256: {PIN}')
    print(f'Books: {len(report["units"])}; chapters: {report["chapter_count"]}; paragraph numbers: {report["paragraph_number_count"]}; page breaks joined: {report["page_break_count"]}; words: {report["word_count"]}')
    print(f'Ledger: {report["ledger_counts"]}')
    print(f'Conservation: {report["conservation"]}')
    print(f'Whole-source conservation: {report["whole_source_conservation"]}')
    print(f'Clean SHA-256: {report["clean_sha256"]}')

if __name__ == '__main__': main()
