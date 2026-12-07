"""Aristotle Stage 2: chunk accepted Stage 1 text, never modify it.

Run from repository root: python corpora/aristotle/chunk.py
Standard library and the existing corpus_kit only. No fetching or model calls.
"""
from bisect import bisect_right, bisect_left
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.chunker import (INITIALS, abbreviation_candidate, end_check,
                                serialise, split_section, word_stats, words)
from corpus_kit.spans import nc

BASE = Path(__file__).resolve().parent
# Owner-accepted Stage 1 inputs. The config is deliberately NOT pinned.
STAGE1_PINS = {
    'manifest.json': 'dcb019db30b510b779d07eb5f28f4e5429d636412410c8ef9936d27f41272439',
    'data/strip_report.json': '8cb0096538b3c65a88fe10623e5210795c7a58de0ce378536e376fcca4fa642e',
    'data/strip_ledger.json': '196da7fce5a6098ac0452ba1acff5cfe27e915083a6f549a412014e20ac59011',
}
UNITS = ([f'eth-{i:02d}' for i in range(1, 11)] +
         [f'pol-{i}' for i in range(1, 9)] + ['poe'] +
         [f'ha-{i}' for i in range(1, 10)])
CHAPTER_COUNTS = {8438: 118, 6762: 103, 6763: 26, 59058: 189}
# Deliberately independent of the config used to choose cuts.
END_ABBREVIATIONS = frozenset('Mr Mrs Dr Prof Rev St Capt Hon etc vol p pp viz cf i.e e.g e g i c II III IV VI VII'.split())
SENTENCE = re.compile(r'''(?<=[.!?])\s+(?=["'\[]?[A-Z])''')
HEADING_LINE = re.compile(r'(?i)(?:BOOK (?:THE [A-Z]+|[IVXLCDM]+)\.?|CHAPTER [IVXLCDM]+\.?|\d{1,2}|APPENDIX\.?|Book VII\. Chapters 12 to 15\. \(Bekker\.\))')
RUN_IN = re.compile(r'(?m)(?<!\S)(?:[IVXLCDM]+\.|\(\d+\))(?=\s|$)')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def nonspace(text):
    return ''.join(c for c in text if not c.isspace())


def check_prose(text, cid, headings):
    """Independent of splitter and size: structural labels are not prose."""
    body = '\n'.join(line for line in text.splitlines()
                     if line.strip() not in headings and not HEADING_LINE.fullmatch(line.strip()))
    body = RUN_IN.sub('', body)
    require(any(c.isalpha() for c in body), f'No-author-prose chunk guard: {cid}')


def validate_config(config, texts):
    maximum = config['max_words']
    require(type(maximum) is int and maximum > 0, 'Invalid max_words')
    require(config['initials'] is True, 'Initials must remain enabled')
    abbreviations = config['abbreviations']
    require(len(set(abbreviations)) == len(abbreviations), 'Duplicate abbreviation')
    require(END_ABBREVIATIONS <= set(abbreviations), 'Required abbreviation missing')
    require(set(config['abbreviation_examples']) == set(abbreviations), 'Abbreviation example inventory')
    for table in (config['abbreviation_examples'], config['initial_examples']):
        for candidate, row in table.items():
            if row['example'] is None:
                require(candidate in END_ABBREVIATIONS and all(
                    abbreviation_candidate(m[0]) != candidate
                    for t in texts.values() for m in re.finditer(r'\S+', t)),
                    f'Absent abbreviation example contradicted: {candidate}')
                continue
            t = texts[row['unit']]; a = row['clean_offset']; token = row['token']
            require(t[a:a+len(token)] == token and abbreviation_candidate(token) == candidate
                    and t.count('\n', 0, a)+1 == row['clean_lf_line']
                    and t[max(0,a-35):a+len(token)+45] == row['example'],
                    f'Abbreviation example mismatch: {candidate}')
    return maximum, frozenset(abbreviations)


def load_inputs():
    blobs = {name: (BASE/name).read_bytes() for name in STAGE1_PINS}
    for name, raw in blobs.items():
        require(sha(raw) == STAGE1_PINS[name], f'Accepted Stage 1 hash mismatch: {name}')
    manifest = json.loads(blobs['manifest.json']); report = json.loads(blobs['data/strip_report.json'])
    require(report['status'] == 'STAGE1_AMENDMENTS_1_3' and report['figure_id'] == manifest['figure_id'] == 'aristotle', 'Stage 1 identity/status')
    units = report['units']
    require([u['unit_id'] for u in units] == UNITS, 'Unit inventory/order')
    require({p.stem for p in (BASE/'data/text').glob('*.txt')} == set(UNITS), 'Unexpected clean unit files')
    texts = {}; hashes = {}
    for u in units:
        uid = u['unit_id']; raw = (BASE/'data/text'/f'{uid}.txt').read_bytes()
        hashes[uid] = sha(raw)
        require(hashes[uid] == u['clean_sha256'], f'Clean hash mismatch: {uid}')
        require(raw.endswith(b'\n') and not raw.endswith(b'\n\n') and b'\r' not in raw, f'Clean LF convention: {uid}')
        text = raw.decode('utf-8')[:-1]
        require(words(text) == u['word_count'] and nc(text) == u['non_whitespace_chars'], f'Clean counts: {uid}')
        texts[uid] = text
    return manifest, report, texts, hashes


def validate_structure(report, texts):
    units = report['units']; counts = Counter(); heading_count = Counter(); locators = []
    for u in units:
        uid = u['unit_id']; text = texts[uid]; cursor = 0; chapters = u['chapters']
        require(bool(chapters) and len({c['chapter'] for c in chapters}) == len(chapters), f'Chapter inventory: {uid}')
        for c in chapters:
            a, b = c['clean_offset'], c['clean_end']
            require(a == cursor and a < b <= len(text), f'Chapter partition: {uid} {c["chapter"]}')
            fragment = text[a:b]
            require(a+len(fragment)-len(fragment.lstrip()) == c['first_prose_offset'] < b, f'Chapter first prose: {uid} {c["chapter"]}')
            cursor = b; counts[u['source']] += 1
            heading_count[(uid,c['chapter'])] += 1
        require(cursor == len(text), f'Chapter partition end: {uid}')
        tokens = u['locator_tokens']; offsets = [t['clean_offset'] for t in tokens]
        require(offsets == sorted(offsets) and len(set(offsets)) == len(offsets), f'Locator order/uniqueness: {uid}')
        for token in tokens:
            require(token['unit'] == uid and any(c['chapter'] == token['chapter'] and c['clean_offset'] <= token['clean_offset'] < c['clean_end'] for c in chapters), f'Locator chapter mapping: {uid}')
        locators.extend(tokens)
        if uid.startswith('ha-'):
            for c in chapters:
                rows = [t for t in tokens if t['chapter'] == c['chapter']]
                require(rows and rows[0]['clean_offset'] <= c['first_prose_offset'] and all(t['kind'] == 'section' for t in rows), f'History section opening: {uid} {c["chapter"]}')
        elif uid.startswith('pol-'):
            require(all(t['kind'] == 'bekker' for t in tokens), f'Politics marker kind: {uid}')
        else:
            require(not tokens, f'Unexpected locator tokens: {uid}')
    require(dict(counts) == CHAPTER_COUNTS, f'Chapter counts: {counts}')
    require(locators == report['locator_inventory'], 'Locator inventory mismatch')
    require(Counter(t['kind'] for t in locators) == {'bekker':161,'section':969}, 'Locator token counts')
    require(sum(t['kind']=='section' and t['value']==0 for t in locators) == 7, 'Section zero count')
    # Every chapter is grounded by the separately recorded Stage 1 heading inventory.
    inventory = Counter((h['unit_id'], h['value']) for h in report['heading_inventory'] if h['kind'] != 'book')
    require(inventory == heading_count, 'Heading inventory/partition mismatch')
    # Check inherited page continuity independently, across chapters AND books.
    page = '1252a'
    for u in units:
        if not u['unit_id'].startswith('pol-'):
            continue
        for c in u['chapters']:
            rows = [t for t in u['locator_tokens'] if t['chapter'] == c['chapter']]
            opening = [t['value'] for t in rows if t['clean_offset'] <= c['first_prose_offset']]
            require(c['initial_bekker'] == (opening[-1] if opening else page), f'Inherited Bekker mismatch: {u["unit_id"]} {c["chapter"]}')
            if rows:
                page = rows[-1]['value']


def traced_split(text, maximum, abbreviations, uid, absolute, refused, trace):
    """Audit kit recursion; exact returned pieces must agree with the kit.

    Refusals are recorded only when sentence enumeration is actually reached.
    Repeated visits to the same source-coordinate candidate are counted.
    """
    if words(text) <= maximum:
        return [text]
    boundaries = [m.start() for m in re.finditer(r'\n\n', text)]; kind = 'paragraph'
    if not boundaries:
        kind = 'sentence'
        for m in SENTENCE.finditer(text):
            pos = m.start(); token = text[:pos].split()[-1]; candidate = abbreviation_candidate(token)
            if candidate is not None and (candidate in abbreviations or INITIALS.fullmatch(candidate+'.')):
                key = (uid, absolute+pos)
                row = refused.setdefault(key, dict(unit=uid, offset=absolute+pos, token=token,
                    candidate=candidate, reasons=(["configured_abbreviation_or_label"] if candidate in abbreviations else []) + (["uppercase_initial"] if INITIALS.fullmatch(candidate+'.') else []), visits=0))
                row['visits'] += 1
                continue
            boundaries.append(pos)
    if not boundaries:
        kind = 'semicolon'; boundaries = [m.end() for m in re.finditer(r';(?=\s)', text)]
    require(bool(boundaries), f'No permitted split boundary in audit: {uid}')
    cut = min(boundaries, key=lambda p: (abs(words(text[:p])-words(text)/2), p))
    left = text[:cut].strip(); tail = text[cut:]; right = tail.strip()
    right_start = absolute+cut+len(tail)-len(tail.lstrip())
    trace[(absolute+len(left),right_start)] = kind
    return (traced_split(left,maximum,abbreviations,uid,absolute,refused,trace)+
            traced_split(right,maximum,abbreviations,uid,right_start,refused,trace))


def locate(unit, chapter, a, b):
    """Use the last token at/before start, and last token before exclusive end.

    Section ranges follow printed order, not numeric order (accepted defects).
    """
    rows = [t for t in unit['locator_tokens'] if t['chapter'] == chapter['chapter']]
    offsets = [t['clean_offset'] for t in rows]
    x = bisect_right(offsets,a)-1; y = bisect_left(offsets,b)-1
    locator = chapter['locator']; extra = {}
    if unit['unit_id'].startswith('pol-'):
        first = rows[x]['value'] if x >= 0 else chapter['initial_bekker']
        last = rows[y]['value'] if y >= 0 else chapter['initial_bekker']
        locator += ', '+first
        extra = dict(bekker_start=first,bekker_end=last,markers_in_chunk=[dict(value=t['value'],clean_offset=t['clean_offset']) for t in rows if a<=t['clean_offset']<b])
    elif unit['unit_id'].startswith('ha-'):
        require(0 <= x <= y < len(rows), f'History locator coverage: {unit["unit_id"]} {chapter["chapter"]} {a}:{b}')
        first, last = rows[x]['value'], rows[y]['value']
        locator += ', §'+str(first)
        extra = dict(section_start=first,section_end=last,section_range=[t['value'] for t in rows[x:y+1]],section_token_offsets=offsets[x:y+1],section_token_ordinals=list(range(x+1,y+2)))
    return locator, extra


def check_chunk(chunk, unit, chapter, text, a, b, headings, maximum):
    cid = chunk['chunk_id']; piece = chunk['text']
    check_prose(piece,cid,headings)
    require(chapter['clean_offset'] <= a < b <= chapter['clean_end'] <= len(text), f'Cross-chapter/unit guard: {cid}')
    require(chunk['book'] == unit['unit_id'], f'Cross-unit metadata guard: {cid}')
    require(piece == text[a:b] and piece == piece.strip(), f'Exact source slice guard: {cid}')
    require(0 < words(piece) == chunk['word_count'] <= maximum, f'Word ceiling/count guard: {cid}')
    require(chunk['locator'] == locate(unit,chapter,a,b)[0], f'Locator guard: {cid}')


def check_conservation(text, pieces, uid):
    joined = '\n'.join(pieces)
    require(nonspace(joined) == nonspace(text) and joined.split() == text.split()
            and sum(words(p) for p in pieces) == words(text), f'Ordered text/word conservation: {uid}')


def check_contamination(text, source, report):
    spec = report['contamination']; hits = [t for t in spec['literal_terms'] if t in text]
    require(not hits, f'Contamination: {hits}')
    patterns = spec['patterns']
    names = ['note_marker']
    if source == 6762:
        names += ['bekker_marker','bekker_broader']
        require('tr.:' not in text and '***' not in text, 'Edition-note contamination')
    if source == 59058:
        names += ['section_number']
    require(not any(re.search(patterns[k],text) for k in names), 'Numbered apparatus contamination')
    require(not re.search(patterns['heading'][str(source)],text), 'Heading contamination')
    if source == 6763:
        require('[' not in text and '{' not in text, 'Poetics bracket contamination')


def main():
    manifest, stage1, texts, hashes = load_inputs()
    config_raw = (BASE/'chunking.json').read_bytes(); config = json.loads(config_raw)
    maximum, abbreviations = validate_config(config,texts)
    validate_structure(stage1,texts)
    provenance = {p['gutenberg_number']:p for p in manifest['source_provenance']}
    translators = {p['gutenberg_number']:p['translator'] for p in manifest['translation_edition']['print_edition']}
    headings = {line.strip() for h in stage1['heading_inventory'] for line in h['text'].splitlines() if line.strip()}
    chunks = []; ranges = []; cuts = []; refused = {}; section_checks = []; per_unit = {}; chapter_ends = []
    for unit in stage1['units']:
        uid = unit['unit_id']; text = texts[uid]; source = unit['source']; unit_chunks = []
        require(unit['source_sha256'] == provenance[source]['sha256'], f'Source provenance: {uid}')
        check_contamination(text,source,stage1)
        for ordinal, chapter in enumerate(unit['chapters'],1):
            lo, hi = chapter['clean_offset'], chapter['clean_end']; fragment = text[lo:hi]
            plain = fragment.strip(); start = lo+len(fragment)-len(fragment.lstrip())
            check_prose(plain,f'{uid} chapter {chapter["chapter"]}',headings)
            try:
                pieces = split_section(plain,maximum,abbreviations,initials=True)
            except ValueError as error:
                raise ValueError(f'{uid} chapter {chapter["chapter"]}: {error}') from error
            trace = {}; local_refused = {}
            require(pieces == traced_split(plain,maximum,abbreviations,uid,start,local_refused,trace), f'Kit/audit split disagreement: {uid} {ordinal}')
            for key,row in local_refused.items():
                p = row['offset']; row.update(chapter=chapter['chapter'],left=text[lo:p].split()[-12:],right=text[p:hi].split()[:12])
                require(key not in refused, f'Refusal duplicated across chapters: {uid}')
                refused[key] = row
            ids = [f'ar-{uid}-{ordinal:02d}-{i:03d}' for i in range(1,len(pieces)+1)]
            # Check all internal cuts, INCLUDING paragraph cuts. Natural chapter
            # ends are not splitter cuts (e.g. Poetics ch. 21 ends in "X.").
            end_check(list(zip(ids,pieces)),END_ABBREVIATIONS,initials=True)
            cursor = start; reconstructed = []; section_chunks = []; actual_trace = {}
            for i,(cid,piece) in enumerate(zip(ids,pieces)):
                a,b = cursor,cursor+len(piece); locator, extra = locate(unit,chapter,a,b)
                chunk = dict(schema_version=1,chunk_id=cid,figure_id='aristotle',work=unit['work'],book=uid,
                    section=ordinal,part=i+1 if len(pieces)>1 else None,parts_total=len(pieces),locator=locator,text=piece,
                    word_count=words(piece),period=manifest['period'],genre=manifest['genre'],translator=translators[source],
                    speakers=None,source=source,source_sha256=provenance[source]['sha256'])
                check_chunk(chunk,unit,chapter,text,a,b,headings,maximum)
                ranges.append(dict(chunk_id=cid,unit=uid,chapter=chapter['chapter'],section=ordinal,clean_offsets=[a,b],locator=locator,**extra))
                section_chunks.append(chunk); reconstructed.append(piece); cursor = b
                if i+1<len(pieces):
                    gap = re.match(r'\s*',text[b:hi])[0]
                    require(bool(gap), f'Missing split whitespace: {cid}')
                    cursor += len(gap); reconstructed.append(gap)
                    kind = 'paragraph' if '\n\n' in gap else 'semicolon' if piece.endswith(';') else 'sentence'
                    if kind == 'sentence':
                        require(piece[-1] in '.!?', f'Unexpected sentence split: {cid}')
                    actual_trace[(b,cursor)] = kind
                    cuts.append(dict(chunk_id=cid,next_chunk_id=ids[i+1],unit=uid,chapter=chapter['chapter'],kind=kind,
                        clean_offsets=[b,cursor],left=text[lo:b].split()[-12:],right=text[cursor:hi].split()[:12]))
            require(actual_trace == trace, f'Cut trace mismatch: {uid} {ordinal}')
            require(cursor == hi-len(fragment)+len(fragment.rstrip()) and ''.join(reconstructed)==plain, f'Exact chapter reconstruction: {uid} {ordinal}')
            check_conservation(fragment,pieces,f'{uid} chapter {ordinal}')
            last = pieces[-1].split()[-1]; candidate = abbreviation_candidate(last)
            if candidate is not None and (candidate in END_ABBREVIATIONS or INITIALS.fullmatch(candidate+'.')):
                chapter_ends.append(dict(unit=uid,chapter=chapter['chapter'],last_token=last,context=pieces[-1].split()[-12:],reason='Natural chapter end, not a splitter cut.'))
            section_checks.append(dict(unit=uid,chapter=chapter['chapter'],section=ordinal,locator=chapter['locator'],clean_offsets=[lo,hi],word_count=words(plain),chunks=len(pieces),sha256=sha(plain.encode('utf-8'))))
            unit_chunks.extend(section_chunks)
        check_conservation(text,[c['text'] for c in unit_chunks],uid)
        per_unit[uid] = dict(chunks=len(unit_chunks),words=words(text),chapters=len(unit['chapters']),word_counts=word_stats(unit_chunks))
        chunks.extend(unit_chunks)
    require(len({c['chunk_id'] for c in chunks}) == len(chunks), 'Duplicate chunk IDs')
    require(len(cuts) == len(chunks)-len(section_checks), 'Cut count reconciliation')
    require(sum(c['word_count'] for c in chunks) == sum(u['word_count'] for u in stage1['units']), 'Corpus word conservation')
    payload,digest = serialise(chunks)
    per_work = {}; per_source = {}
    for source in CHAPTER_COUNTS:
        group = [c for c in chunks if c['source']==source]; work = group[0]['work']; count = sum(c['word_count'] for c in group)
        per_work[work] = dict(chunks=len(group),words=count,word_counts=word_stats(group))
        source_report = stage1['per_source'][str(source)]
        require(count == source_report['kept_words'],f'Per-source word conservation: {source}')
        per_source[str(source)] = {k:source_report[k] for k in ('envelope_words','kept_words','stripped_words_by_category','envelope_stripped_words_by_category','conservation','counts')}
        per_source[str(source)].update(chunk_words=count,chunks=len(group),chunk_nonwhitespace_chars=sum(nc(c['text']) for c in group))
        require(per_source[str(source)]['chunk_nonwhitespace_chars'] == source_report['conservation']['kept'],f'Per-source character conservation: {source}')
    refusals = [refused[k] for k in sorted(refused)]; split_counts = {k:sum(c['kind']==k for c in cuts) for k in ('paragraph','sentence','semicolon')}
    report = dict(schema_version=1,figure_id='aristotle',max_words=maximum,total_chunks=len(chunks),unit_count=len(per_unit),
        section_count=len(section_checks),word_counts=word_stats(chunks),p90_method='nearest rank',total_words=sum(c['word_count'] for c in chunks),
        per_work=per_work,per_source=per_source,per_unit=per_unit,section_checks=section_checks,chunk_ranges=ranges,
        split_counts=split_counts,cuts=cuts,nonparagraph_splits=[c for c in cuts if c['kind']!='paragraph'],
        refused_cuts=refusals,refused_cut_count=len(refusals),refused_cut_visits=sum(r['visits'] for r in refusals),
        refused_cut_definition='Unique clean-unit offsets refused by abbreviation/initial exclusions in sentence scans actually reached by recursive kit algorithm; visits count repeated scans.',
        natural_chapter_end_exemptions=chapter_ends,abbreviations=config['abbreviations'],abbreviation_examples=config['abbreviation_examples'],
        initial_examples=config['initial_examples'],abbreviation_policy=config['abbreviation_policy'],
        clean_sha256=hashes,stage1_input_sha256=STAGE1_PINS,config_sha256=sha(config_raw),chunk_script_sha256=sha(Path(__file__).read_bytes()),chunks_sha256=digest,
        conservation='Exact source slices and gap reconstruction per chapter; ordered non-whitespace and whitespace-delimited tokens per chapter/unit; per-source and total counts.',
        pending=stage1['pending'],metadata_only_chunks=0,
        under_40_chunks=[dict(chunk_id=c['chunk_id'],locator=c['locator'],word_count=c['word_count'],text=c['text']) for c in chunks if c['word_count']<40],
        structural_counts={'units':{'found':len(per_unit),'expected':28},'chapter_regions':{'found':len(section_checks),'expected':436},
            'printed_chapters':{'found':len(section_checks)-1,'expected':435},'bekker_tokens':{'found':sum(t['kind']=='bekker' for t in stage1['locator_inventory']),'expected':161},
            'history_numbered_tokens':{'found':sum(t['kind']=='section' and t['value']!=0 for t in stage1['locator_inventory']),'expected':962},
            'history_zero_tokens':{'found':sum(t['kind']=='section' and t['value']==0 for t in stage1['locator_inventory']),'expected':7}},
        token_gate='Not run; owner runs locally.')
    # Outputs are written only after all checks have passed.
    (BASE/'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    report_raw = (json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
    (BASE/'data/chunk_report.json').write_bytes(report_raw)
    print(f'Chunks: {len(chunks)}; units: {len(per_unit)}; sections: {len(section_checks)}; words: {report["total_words"]}')
    print(f'Words min/median/p90/max: {report["word_counts"]}')
    for work,v in per_work.items():
        print(f'{work}: {v["chunks"]} chunks; {v["words"]} words; {v["word_counts"]}')
    print(f'Cuts: {split_counts}; refused unique candidates: {len(refusals)}; visits: {report["refused_cut_visits"]}')
    print(f'Natural chapter end exemptions: {len(chapter_ends)}; metadata-only chunks: 0')
    print('Accepted inputs, chapter boundaries, locators, exact reconstruction, conservation, contamination and independent end check: PASS')
    for name,d in [('chunk.py',report['chunk_script_sha256']),('chunking.json',report['config_sha256']),('data/chunks.jsonl',digest),('data/chunk_report.json',sha(report_raw))]:
        print(f'SHA-256 {name}: {d}')


if __name__ == '__main__':
    main()
