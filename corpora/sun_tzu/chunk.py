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

BASE=Path('corpora/sun_tzu')
ROMANS='I II III IV V VI VII VIII IX X XI XII XIII'.split()
END_ABBREVIATIONS=frozenset(('Mr','Mrs','Dr','Prof','Rev','St','Capt','Hon','etc','vol','p','pp','viz','cf','i.e','e.g'))
UNIT=re.compile(r'(?m)^\[\[unit ([IVX]+) \| ([^\n]+)\]\]$')
PARA=re.compile(r'\[\[section (\d+)-(\d+)\]\] (.+)')


def units(clean):
    headings=list(UNIT.finditer(clean))
    if not headings or headings[0].start()!=0 or [h[1] for h in headings]!=ROMANS:
        raise ValueError('Chapter sequence')
    for i,h in enumerate(headings):
        body=clean[h.end():headings[i+1].start() if i+1<len(headings) else len(clean)].strip()
        starts=[]; marks=[]; paragraphs=[]; offset=0
        for p in body.split('\n\n'):
            m=PARA.fullmatch(p)
            if not m or '[[' in m[3]: raise ValueError(f'Invalid paragraph {h[1]}')
            lo,hi=int(m[1]),int(m[2]); text=m[3]
            if lo>hi or (not marks and lo!=1) or (marks and (lo,hi)!=marks[-1] and lo!=marks[-1][1]+1):
                raise ValueError(f'Locator sequence {h[1]}: {lo}-{hi}')
            starts.append(offset); marks.append((lo,hi)); paragraphs.append(text); offset+=len(text)+2
        yield h[1],h[2],'\n\n'.join(paragraphs),starts,marks


def main():
    config=json.loads((BASE/'chunking.json').read_text(encoding='utf-8'))
    manifest=json.loads((BASE/'manifest.json').read_text(encoding='utf-8'))
    if config['unit']!='chapter' or config['max_words']!=340 or not config['initials']:
        raise ValueError('Chunking config differs from approved design')
    raw=(BASE/'data/clean/art_of_war.txt').read_bytes(); clean=raw.decode('utf-8')
    chunks=[]; cuts=[]; mid=[]; split_units=[]; counts=Counter()
    for roman,title,plain,starts,marks in units(clean):
        pieces=split_section(plain,config['max_words'],frozenset(config['abbreviations']),initials=True)
        ids=[f'st-{ROMANS.index(roman)+1:02d}-{i:03d}' for i in range(1,len(pieces)+1)]
        end_check(list(zip(ids,pieces)),END_ABBREVIATIONS,initials=True)
        if ' '.join(plain.split())!=' '.join(' '.join(pieces).split()): raise ValueError(f'Text changed {roman}')
        if len(pieces)>1: split_units.append(dict(unit=roman,parts=len(pieces)))
        offset=0; ends=[p-2 for p in starts[1:]]+[len(plain)]
        for i,(cid,piece) in enumerate(zip(ids,pieces)):
            a=offset; b=a+len(piece)
            if not plain.startswith(piece,a): raise ValueError(f'Offset mismatch {cid}')
            first=bisect.bisect_right(starts,a)-1; last=bisect.bisect_left(starts,b)-1
            lo,hi=marks[first][0],marks[last][1]
            locator=f'Art of War, {roman}. {title}, §{lo}'+(f'–{hi}' if lo!=hi else '')
            if a not in starts or b not in ends:
                mid.append(dict(chunk_id=cid,locator=locator,mid_paragraph_start=a not in starts,mid_paragraph_end=b not in ends,first_12=piece.split()[:12],last_12=piece.split()[-12:]))
            chunks.append(dict(schema_version=1,chunk_id=cid,figure_id=manifest['figure_id'],work='The Art of War',book=roman,section=None,part=None,parts_total=1,locator=locator,text=piece,word_count=words(piece),period=manifest['period'],genre=manifest['genre'],translator='Lionel Giles',speakers=None,source=66706,source_sha256=manifest['source_provenance'][0]['sha256']))
            counts[roman]+=1; offset=b
            if i+1<len(pieces):
                gap=re.match(r'\s*',plain[b:])[0]; offset+=len(gap)
                if '\n\n' not in gap:
                    if piece[-1] not in '.!?;': raise ValueError(f'Unexpected split {cid}')
                    cuts.append(dict(chunk_id=cid,kind='semicolon' if piece[-1]==';' else 'sentence',left=piece.split()[-12:],right=pieces[i+1].split()[:12]))
        if offset!=len(plain): raise ValueError(f'Unconsumed text {roman}')
    if len({c['chunk_id'] for c in chunks})!=len(chunks) or any(c['word_count']>340 for c in chunks): raise ValueError('Chunk IDs or word ceiling')
    payload,sha=serialise(chunks); stats=word_stats(chunks)
    split_counts={k:sum(c['kind']==k for c in cuts) for k in ('sentence','semicolon')}
    report=dict(schema_version=1,total_chunks=len(chunks),unit_count=len(counts),word_counts=stats,p90_method='nearest rank',split_units=split_units,chunks_sha256=sha,clean_sha256={'art_of_war':hashlib.sha256(raw).hexdigest()},config_sha256=hashlib.sha256((BASE/'chunking.json').read_bytes()).hexdigest(),per_work={'The Art of War':len(chunks)},per_unit=dict(counts),nonparagraph_splits=cuts,split_counts=split_counts,mid_paragraph_chunks=mid,mid_paragraph_count=len(mid))
    (BASE/'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE/'data/chunk_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; words min/median/p90/max: {stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Per unit: {dict(counts)}')
    print(f'chunks.jsonl SHA-256: {sha}')
    print(f'Nonparagraph splits: {split_counts}; mid-paragraph chunks: {len(mid)}')

if __name__=='__main__': main()
