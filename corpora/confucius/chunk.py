"""Chunk the verified translation from repository root, without model calls."""
import bisect
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.chunker import end_check, serialise, split_section, word_stats, words  # noqa: E402

BASE=Path('corpora/confucius')
ROMANS='I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX'.split()
END_ABBREVIATIONS=frozenset(('Mr','Mrs','Dr','Prof','Rev','St','Capt','Hon','etc','vol','p','pp','viz','cf','i.e','e.g'))
UNIT=re.compile(r'(?m)^\[\[unit ([IVXL]+) \| ([^\n]+)\]\]$')
CHAPTER=re.compile(r'(?m)^\[\[chapter (\d+)\]\] ')


def units(clean):
    """(roman, title, chapter texts) per book; chapters by position, 1…n, in order."""
    headings=list(UNIT.finditer(clean))
    if not headings or headings[0].start()!=0 or [h[1] for h in headings]!=ROMANS:
        raise ValueError('Book sequence')
    for i,h in enumerate(headings):
        body=clean[h.end():headings[i+1].start() if i+1<len(headings) else len(clean)]
        marks=list(CHAPTER.finditer(body))
        if not marks or body[:marks[0].start()].strip() or [int(m[1]) for m in marks]!=list(range(1,len(marks)+1)):
            raise ValueError(f'Chapter sequence {h[1]}')
        chapters=[body[m.end():marks[j+1].start() if j+1<len(marks) else len(body)].strip() for j,m in enumerate(marks)]
        if any(not c or '[[' in c for c in chapters): raise ValueError(f'Invalid chapter {h[1]}')
        yield h[1],h[2],chapters


def main():
    config=json.loads((BASE/'chunking.json').read_text(encoding='utf-8'))
    manifest=json.loads((BASE/'manifest.json').read_text(encoding='utf-8'))
    if config['unit']!='book' or config['max_words']!=340 or not config['initials']:
        raise ValueError('Chunking config differs from approved design')
    maximum=config['max_words']
    raw=(BASE/'data/clean/analects.txt').read_bytes(); clean=raw.decode('utf-8')
    chunks=[]; cuts=[]; chapter_cuts=0; split_units=[]; split_chapters=[]; counts=Counter(); labels={}
    for roman,title,chapters in units(clean):
        labels[roman]=f'Book {roman} ({title})'
        # Chapters are joined by a blank line, the only paragraph boundary the splitter sees.
        plain='\n\n'.join(chapters); starts=[]; offset=0
        for c in chapters: starts.append(offset); offset+=len(c)+2
        ends=[a+len(c) for a,c in zip(starts,chapters)]
        pieces=split_section(plain,maximum,frozenset(config['abbreviations']),initials=True)
        book=ROMANS.index(roman)+1
        ids=[f'cf-b{book:02d}-{i:03d}' for i in range(1,len(pieces)+1)]
        end_check(list(zip(ids,pieces)),END_ABBREVIATIONS,initials=True)
        if ' '.join(plain.split())!=' '.join(' '.join(pieces).split()): raise ValueError(f'Text changed {roman}')
        if len(pieces)>1: split_units.append(dict(unit=roman,parts=len(pieces)))
        offset=0; spans=[]
        for i,piece in enumerate(pieces):
            a=offset; b=a+len(piece)
            if not plain.startswith(piece,a): raise ValueError(f'Offset mismatch {ids[i]}')
            first=bisect.bisect_right(starts,a)-1; last=bisect.bisect_left(starts,b)-1
            if i+1<len(pieces):
                gap=re.match(r'\s*',plain[b:])[0]
                if b in ends:
                    chapter_cuts+=1
                else:
                    # Acceptance: a cut off a chapter boundary only inside a chapter over max_words.
                    c=last+1; size=words(chapters[last])
                    kind='paragraph' if '\n\n' in gap else 'semicolon' if piece[-1]==';' else 'sentence'
                    cut=dict(chunk_id=ids[i],book=roman,chapter=c,chapter_words=size,kind=kind,left=piece.split()[-12:],right=pieces[i+1].split()[:12])
                    cuts.append(cut)
                    if size<=maximum: raise ValueError(f'Acceptance: split inside {roman}.{c} ({size} words, not over {maximum}) at {ids[i]}')
                    if kind=='sentence' and piece[-1] not in '.!?': raise ValueError(f'Unexpected split {ids[i]}')
            whole=a in starts and b in ends
            if not whole and first!=last: raise ValueError(f'Chunk crosses a chapter boundary mid-chapter {ids[i]}')
            spans.append((a,b,first,last,whole)); offset=b
            if i+1<len(pieces): offset+=len(gap)
        if offset!=len(plain): raise ValueError(f'Unconsumed text {roman}')
        parts=Counter(first for _,_,first,_,whole in spans if not whole); seen=Counter()
        for c,n in sorted(parts.items()): split_chapters.append(dict(book=roman,chapter=c+1,words=words(chapters[c]),parts=n))
        for cid,piece,(a,b,first,last,whole) in zip(ids,pieces,spans):
            if whole:
                lo,hi=first+1,last+1; part=None; total=1
                locator=f'Analects {roman}.{lo}'+(f'–{hi}' if lo!=hi else '')
            else:
                seen[first]+=1; part=seen[first]; total=parts[first]
                locator=f'Analects {roman}.{first+1} (part {part} of {total})'
            chunks.append(dict(schema_version=1,chunk_id=cid,figure_id=manifest['figure_id'],work='The Analects',book=roman,section=None,part=part,parts_total=total,locator=locator,text=piece,word_count=words(piece),period=manifest['period'],genre=manifest['genre'],translator='James Legge',speakers=None,source=3330,source_sha256=manifest['source_provenance'][0]['sha256']))
            counts[roman]+=1
    if len({c['chunk_id'] for c in chunks})!=len(chunks) or any(c['word_count']>maximum for c in chunks): raise ValueError('Chunk IDs or word ceiling')
    payload,sha=serialise(chunks); stats=word_stats(chunks)
    split_counts={k:sum(c['kind']==k for c in cuts) for k in ('paragraph','sentence','semicolon')}
    report=dict(schema_version=1,total_chunks=len(chunks),unit_count=len(counts),unit_labels=labels,word_counts=stats,p90_method='nearest rank',split_units=split_units,chunks_sha256=sha,clean_sha256={'analects':hashlib.sha256(raw).hexdigest()},config_sha256=hashlib.sha256((BASE/'chunking.json').read_bytes()).hexdigest(),per_work={'The Analects':len(chunks)},per_unit=dict(counts),chapter_boundary_splits=chapter_cuts,nonchapter_splits=cuts,split_counts=split_counts,split_chapters=split_chapters)
    (BASE/'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE/'data/chunk_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; words min/median/p90/max: {stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per unit: {dict(counts)}')
    print(f'chunks.jsonl SHA-256: {sha}')
    print(f'Splits on chapter boundaries: {chapter_cuts}; off chapter boundaries: {split_counts}')
    for c in cuts: print(f'  {c["chunk_id"]}: inside {c["book"]}.{c["chapter"]} ({c["chapter_words"]} words), {c["kind"]}')

if __name__=='__main__': main()
