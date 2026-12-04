"""Chunk the verified, settled Shakespeare works without model calls."""
import bisect
import hashlib
import json
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parent
sys.path.insert(0,str(BASE.parents[1]))
from corpus_kit.chunker import split_section, end_check, serialise, word_stats, words

# Independent of the selection configuration, as in Plato's recipe.
END_ABBREVIATIONS = frozenset(('Mr','Mrs','Dr','Prof','Rev','St','Capt','Hon','etc','vol','p','pp','viz','cf','i.e','e.g'))
ORDER = (1524,1533,1531,1532,1522,1503,1521,1530,1513,1540,1041)
UNIT = re.compile(r'(?m)^\[\[unit ([^\n]+?) \| ([^\n]+)\]\]$')
PARA = re.compile(r'(?m)^\[\[paragraph (\d+)\]\]$')


def require(condition,message):
    if not condition: raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def norm(text):
    return ' '.join(text.split())


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def parse_units(clean,work,metadata):
    markers=list(UNIT.finditer(clean))
    require(markers and markers[0].start()==0 and len(markers)==len(metadata),f'{work}: unit markers')
    for i,(m,u) in enumerate(zip(markers,metadata)):
        require((m[1],m[2])==(u['unit_id'],f'{work}, {u["label"]}'),f'{work}: unit marker mismatch')
        content=clean[m.end():markers[i+1].start() if i+1<len(markers) else len(clean)].strip('\n')
        pm=list(PARA.finditer(content)); ps=u['paragraphs']
        require(pm and pm[0].start()==0 and len(pm)==len(ps),f'{m[1]}: paragraph coverage')
        paragraphs=[]
        for j,(p,meta) in enumerate(zip(pm,ps),1):
            require(int(p[1])==meta['number']==j,f'{m[1]}: paragraph sequence')
            text=content[p.end():pm[j].start() if j<len(pm) else len(content)].strip('\n')
            require(text and '[' not in text and ']' not in text and '\n\n' not in text,f'{m[1]}:{j}: invalid paragraph')
            require(words(text)==meta['words'],f'{m[1]}:{j}: word count mismatch')
            if meta['label'] is not None:
                require(text.split('\n',1)[0].strip()==meta['label'],f'{m[1]}:{j}: speaker label mismatch')
            paragraphs.append(text)
        yield u,m[2],paragraphs


def main():
    data=BASE/'data'; config_path=BASE/'chunking.json'; config=load_json(config_path)
    manifest=load_json(BASE/'manifest.json'); strip=load_json(data/'strip_report.json')
    register_bytes=(data/'register.json').read_bytes(); register=json.loads(register_bytes)
    require(digest(register_bytes)==strip['settled_register_sha256'],'settled register hash mismatch')
    require(digest((data/'stage_a_register.json').read_bytes())==strip['stage_a_register_sha256']=='3deebbbd382066da3b805f4586b99ec3d70beaae6cd7a3c2d7b5022dae744dc2','Stage A register hash mismatch')
    require(config['max_words']==280 and config['unit']=='scene_section_or_sonnet' and config['initials'] is True and frozenset(config['abbreviations'])==END_ABBREVIATIONS,'chunking configuration drift')
    provenance={p['gutenberg_number']:p for p in manifest['source_provenance']}
    require(tuple(p['gutenberg_number'] for p in manifest['source_provenance'])==ORDER,'manifest source order')
    require(manifest['figure_id']=='william_shakespeare','manifest identity')
    exclusions=[f'pg{n}: {cat}: {count} spans' for n in ORDER for cat,count in strip['per_work'][str(n)]['ledger_counts'].items()]
    require(manifest['exclusions']==exclusions,'manifest exclusion ledger mismatch')
    chunks=[]; cuts=[]; mid=[]; orphan=[]; hashes={}; per_work={}; per_unit={}; split_units=[]
    for n in ORDER:
        info=strip['per_work'][str(n)]; r=register[str(n)]; work=info['work']; slug=work.lower().replace(' ','_')
        require(info['source_sha256']==r['source_sha256']==provenance[n]['sha256'],f'{work}: source pin')
        raw=(data/'clean'/f'{slug}.txt').read_bytes(); hashes[slug]=digest(raw)
        require(hashes[slug]==info['clean_sha256'],f'{work}: clean hash mismatch')
        start_work=len(chunks); all_plain=[]; all_pieces=[]; work_paras=0
        for u,locator_base,paragraphs in parse_units(raw.decode('utf-8'),work,info['units']):
            uid=u['unit_id']; ps=u['paragraphs']; plain='\n\n'.join(paragraphs); all_plain.append(plain)
            starts=[]; ends=[]; offset=0; label_ranges=[]; expected_names=[]
            for j,(text,meta) in enumerate(zip(paragraphs,ps)):
                starts.append(offset); ends.append(offset+len(text.rstrip()))
                label=meta['label']
                if label is not None:
                    require(label in r['named_speakers'] and meta['named_speakers']==r['named_speakers'][label],f'{uid}:{j+1}: named speaker mapping')
                    label_ranges.append((offset,offset+len(text.split('\n',1)[0]),meta['named_speakers']))
                    expected_names.append(meta['named_speakers'])
                else:
                    require(n==1041 or (n==1530 and u['label']=='IV.1' and meta['source_lines']==list(range(3013,3021))),f'{uid}:{j+1}: unlabelled speech')
                    require(meta['named_speakers']==[],f'{uid}:{j+1}: fabricated speaker')
                    expected_names.append([])
                offset+=len(text)+2
            require(words(plain)==u['words'],f'{uid}: unit word count')
            try:
                pieces=split_section(plain,config['max_words'],frozenset(config['abbreviations']),initials=True)
            except ValueError as e:
                raise ValueError(f'{work}, {u["label"]}: {e}') from e
            ids=[f'ws-{uid}-{j:03d}' for j in range(1,len(pieces)+1)]
            end_check(list(zip(ids,pieces)),END_ABBREVIATIONS,initials=True)
            require(norm(plain)==norm(' '.join(pieces)),f'{uid}: chunk text changed')
            all_pieces.extend(pieces); per_unit[uid]=len(pieces); work_paras+=len(paragraphs)
            if len(pieces)>1: split_units.append(dict(unit=uid,parts=len(pieces)))
            offset=0
            for j,(cid,piece) in enumerate(zip(ids,pieces)):
                a=offset
                if not plain.startswith(piece,a):
                    # split_section strips boundary whitespace on recursive splits.
                    a+=len(re.match(r'\s*',plain[a:])[0])
                b=a+len(piece)
                require(plain.startswith(piece,a),f'{cid}: piece offset mismatch')
                first=bisect.bisect_right(starts,a)-1; last=bisect.bisect_left(starts,b)-1
                require(0<=first<=last<len(ps),f'{cid}: paragraph range')
                locator=locator_base if n==1041 else locator_base+f', ¶{first+1}'+(f'–{last+1}' if last!=first else '')
                speakers=list(dict.fromkeys(name for names in expected_names[first:last+1] for name in names))
                # Independently reconstruct from actual labels in the chunk plus
                # the voice of a paragraph that it starts inside.
                actual=[]
                if a>starts[first]: actual.extend(expected_names[first])
                for x,y,names in label_ranges:
                    if a<=x<b:
                        require(y<=b,f'{cid}: split inside a printed label')
                        actual.extend(names)
                    elif x<a<y: raise ValueError(f'{cid}: split inside a printed label')
                require(speakers==list(dict.fromkeys(actual)),f'{cid}: speaker attribution mismatch')
                mid_start=a>starts[first] and bool(plain[starts[first]:a].strip())
                mid_end=b<ends[last] and bool(plain[b:ends[last]].strip())
                if n!=1041 and (mid_start or mid_end):
                    mid.append(dict(chunk_id=cid,locator=locator,starts_inside_speech=mid_start,ends_inside_speech=mid_end,
                                    first_12=piece.split()[:12],last_12=piece.split()[-12:]))
                if n==1530:
                    for k in range(first,last+1):
                        if ps[k]['label'] is None:
                            require(a<=starts[k] and b>=ends[k],f'{cid}: orphan song split')
                            orphan.append(dict(chunk_id=cid,locator=locator,paragraph=k+1,source_lines=ps[k]['source_lines'],speakers=speakers))
                chunks.append(dict(schema_version=1,chunk_id=cid,figure_id=manifest['figure_id'],work=work,
                                   book=u['book'],section=u['section'],part=None,parts_total=1,locator=locator,text=piece,
                                   word_count=words(piece),period=manifest['period'],genre=manifest['genre'],translator=None,
                                   speakers=speakers,source=n,source_sha256=provenance[n]['sha256']))
                offset=b
                if j+1<len(pieces):
                    gap=re.match(r'\s*',plain[b:])[0]; offset+=len(gap)
                    if '\n\n' not in gap:
                        require(piece[-1] in '.!?;',f'{cid}: unexpected split')
                        cuts.append(dict(chunk_id=cid,next_chunk_id=ids[j+1],locator=locator,kind='semicolon' if piece[-1]==';' else 'sentence',
                                         paragraph=last+1,left=piece.split()[-12:],right=pieces[j+1].split()[:12]))
            require(not plain[offset:].strip(),f'{uid}: unconsumed text')
        own=chunks[start_work:]
        require(norm(' '.join(all_plain))==norm(' '.join(all_pieces)),f'{work}: rebuilt chunk text')
        require(work_paras==info['paragraphs'] and sum(c['word_count'] for c in own)==info['words'],f'{work}: work totals')
        per_work[work]=dict(units=len(info['units']),paragraphs=work_paras,words=info['words'],chunks=len(own),word_stats=word_stats(own))
    require(len(orphan)==1,'orphan song chunk count')
    require(len({c['chunk_id'] for c in chunks})==len(chunks),'duplicate chunk ID')
    require(all(0<c['word_count']<=280 for c in chunks),'word ceiling')
    require(len(per_unit)==368,'unit count')
    result,sha=serialise(chunks); stats=word_stats(chunks)
    split_counts={kind:sum(c['kind']==kind for c in cuts) for kind in ('sentence','semicolon')}
    report=dict(schema_version=1,total_chunks=len(chunks),total_words=sum(c['word_count'] for c in chunks),
                unit_count=len(per_unit),paragraph_count=sum(w['paragraphs'] for w in per_work.values()),
                word_counts=stats,p90_method='nearest rank',per_work=per_work,per_unit=per_unit,split_units=split_units,
                chunks_sha256=sha,clean_sha256=hashes,config_sha256=digest(config_path.read_bytes()),
                nonparagraph_splits=cuts,split_counts=split_counts,mid_speech=mid,mid_speech_count=len(mid),orphan_song=orphan[0])
    (data/'chunks.jsonl').write_bytes(result.encode('utf-8'))
    (data/'chunk_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    for work,w in per_work.items(): print(f'{work}: {w}')
    print(f'Chunks: {len(chunks)}; words: {report["total_words"]}; min/median/p90/max: {stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Units: {len(per_unit)}; paragraphs: {report["paragraph_count"]}')
    print('chunks.jsonl SHA-256:',sha)
    print(f'Nonparagraph splits: {split_counts}; mid-speech chunks: {len(mid)}')
    print('Orphan song:',orphan[0])

if __name__=='__main__': main()
