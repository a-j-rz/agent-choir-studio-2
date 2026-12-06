"""Deterministically chunk the accepted H1 unit texts; never modify Stage 1."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.chunker import (abbreviation_candidate, INITIALS, end_check,
                                serialise, split_section, word_stats, words)
from corpus_kit.spans import nc, unique

BASE = Path(__file__).resolve().parent
# Deliberately independent of the config used to choose cut positions.
END_ABBREVIATIONS = frozenset('Mr Mrs Dr Prof Rev St Capt Hon etc vol p pp viz cf i.e e.g Fig ff loc op cit Jahrb Vol No Figs FIG Cf Cp Mlle Mme Sts Fr Th u poln lib Kal Apr v vv chap Eph Col Heb cent cm mm w.c e g i c'.split())
SENTENCE = re.compile(r'''(?<=[.!?])\s+(?=["'\[]?[A-Z])''')

def require(condition, message):
    if not condition:
        raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2)+'\n').encode('utf-8')

def nonspace(text):
    return ''.join(c for c in text if not c.isspace())

def traced_split(text, maximum, abbreviations, initials, uid, absolute, refused):
    """Audit kit's recursive candidate enumeration, then compare to kit output.

    Count a candidate offset once per unit, even if examined at several recursion
    levels. Count visits separately. Only examine sentences when the kit does.
    """
    if words(text) <= maximum:
        return [text]
    boundaries = [m.start() for m in re.finditer(r'\n\n', text)]
    if not boundaries:
        for m in SENTENCE.finditer(text):
            pos=m.start(); token=text[:pos].split()[-1]; c=abbreviation_candidate(token)
            excluded=c is not None and (c in abbreviations or bool(initials and INITIALS.fullmatch(c+'.')))
            if excluded:
                if c=='I' and token=='I.':
                    key=(uid,absolute+pos)
                    row=refused.setdefault(key,dict(unit=uid,offset=absolute+pos,token=token,
                        left=text[:pos].split()[-12:],right=text[pos:].split()[:12],visits=0))
                    row['visits']+=1
                continue
            boundaries.append(pos)
    if not boundaries:
        boundaries=[m.end() for m in re.finditer(r';(?=\s)',text)]
    require(bool(boundaries),f'{uid}: no permitted split boundary in audit')
    midpoint=words(text)/2
    cut=min(boundaries,key=lambda pos:(abs(words(text[:pos])-midpoint),pos))
    left=text[:cut].strip(); tail=text[cut:]; right=tail.strip()
    right_offset=absolute+cut+len(tail)-len(tail.lstrip())
    return (traced_split(left,maximum,abbreviations,initials,uid,absolute,refused)+
            traced_split(right,maximum,abbreviations,initials,uid,right_offset,refused))

def heading_boundaries(text, rows, uid):
    positions=[]
    for row in rows:
        marker=row['clean_marker']
        p=unique('\n'+text+'\n','\n'+marker+'\n\n')
        require(not positions or positions[-1][0]<p,f'Heading order {uid}')
        positions.append((p,row))
    return positions

# A blank-line gap only: leave the indentation of the following line intact.
BLANK = re.compile(r'\n(?:[ \t]*\n)+')
ORNAMENT = re.compile(r'(?m)^[ \t]*\*       \*       \*       \*       \*$')
SIGNATURES = {
    'cp-preface-1': '    C. G. JUNG.\n\n    ZÜRICH,\n    _January, 1916_.',
    'cp-preface-2': '    C. G. JUNG.\n\n    _June, 1917._',
    'cp-14-foreword': '    C. G. JUNG.\n\n    KÜSNACHT-ZÜRICH,\n    _March, 1917_.',
    'pu-note': '                                                             C. G. JUNG.\n\n ZURICH.',
}
FERRERO_START = '“_Therefore theory, which gives to facts their value and significance,'
FERRERO_END = '         _Les Lois Psychologiques du Symbolisme—1895. Preface, p. viii._'
DUCUNT = '_Ducunt volentem fata, nolentem trahunt._'

def attachment_inventory(text, boundaries, uid):
    """Source-coordinate spans, independent of the whitespace edit plan."""
    spans=[]
    for p,row in boundaries:
        spans.append((p,p+len(row['clean_marker']),'heading',row['text']))
    for m in ORNAMENT.finditer(text):
        spans.append((m.start(),m.end(),'ornament',m.group().strip()))
    sig=SIGNATURES.get(uid)
    if sig:
        p=unique(text,sig)
        require(p+len(sig)==len(text),f'Signature not at unit end: {uid}')
        spans.append((p,p+len(sig),'signature',sig.strip()))
    require(len(re.findall(r'(?m)^[ \t]*C\. G\. JUNG\.$',text))==bool(sig),f'Signature inventory {uid}')
    if uid=='cp-03':
        require(unique(text,DUCUNT)==0,'Ducunt epigraph must open unit')
        spans.append((0,len(DUCUNT),'epigraph',DUCUNT))
    if uid=='pu-1-intro':
        require(unique(text,FERRERO_START)==0,'Ferrero epigraph must open unit')
        end=unique(text,FERRERO_END)+len(FERRERO_END)
        spans.append((0,end,'epigraph','Ferrero motto and citation'))
    spans.sort()
    require(all(a[1]<=b[0] for a,b in zip(spans,spans[1:])),f'Overlapping attachments {uid}')
    return spans

def heading_groups(text,boundaries):
    """Adjacent headings are a single opening stack, not separate sections."""
    groups=[]
    for p,row in boundaries:
        if groups:
            q,last=groups[-1][-1]
            if not text[q+len(last['clean_marker']):p].strip():
                groups[-1].append((p,row)); continue
        groups.append([(p,row)])
    return groups

def section_plan(text, groups):
    starts=([(0,[])] if not groups or groups[0][0][0]!=0 else [])+[(g[0][0],g) for g in groups]
    for i,(a,g) in enumerate(starts):
        b=starts[i+1][0] if i+1<len(starts) else len(text)
        fragment=text[a:b]; plain=fragment.strip(); offset=a+len(fragment)-len(fragment.lstrip())
        if plain:
            yield offset,plain,g

def attachment_edits(text,spans,uid):
    edits=[]
    for a,b,kind,label in spans:
        if kind=='signature':
            before=[m for m in BLANK.finditer(text,0,a) if m.end()==a]
            require(len(before)==1,f'Signature preceding gap {uid}')
            edits.append((before[0].start(),before[0].end(),kind,label))
        else:
            m=BLANK.match(text,b)
            require(m is not None,f'Missing following blank line {uid}: {label}')
            edits.append((m.start(),m.end(),kind,label))
        # Signatures and multi-paragraph opening mottos are indivisible blocks.
        if kind in ('signature','epigraph'):
            edits.extend((m.start(),m.end(),kind,label) for m in BLANK.finditer(text,a,b))
    edits.sort()
    require(all(a[1]<=b[0] for a,b in zip(edits,edits[1:])),f'Overlapping whitespace edits {uid}')
    return edits

def attach_section(plain,offset,edits,uid):
    """Apply only approved blank-line edits, returning a source-offset map."""
    end=offset+len(plain); cursor=0; pieces=[]; positions=[]; applied=[]
    for a,b,kind,label in edits:
        if not offset<=a<end: continue
        require(b<=end,f'Attachment crosses section: {uid}: {label}')
        x,y=a-offset,b-offset
        require(BLANK.fullmatch(plain[x:y]) is not None,f'Nonblank attachment edit {uid}')
        pieces.extend((plain[cursor:x],'\n'))
        positions.extend(range(offset+cursor,a)); positions.append(a)
        applied.append(dict(unit=uid,offset=a,end=b,kind=kind,label=label,removed_newlines=plain[x:y].count('\n')-1))
        cursor=y
    pieces.append(plain[cursor:]); positions.extend(range(offset+cursor,end))
    attached=''.join(pieces)
    require(len(positions)==len(attached) and nonspace(attached)==nonspace(plain) and attached.split()==plain.split(),f'Whitespace-only attachment {uid}')
    return attached,positions,applied

def check_crossing(uid, a, b, independent_groups):
    for group in independent_groups:
        pos,row=group[0]
        require(not a<pos<b,f'Cross-heading guard: {uid} LF {row["lf_line"]} inside chunk [{a},{b})')

def check_not_metadata_only(text,a,b,spans,cid):
    cursor=a; prose=[]
    for lo,hi,kind,label in spans:
        if hi<=a or lo>=b: continue
        prose.append(text[cursor:max(cursor,lo)])
        cursor=max(cursor,min(hi,b))
    prose.append(text[cursor:b])
    require(bool(''.join(prose).strip()),f'Metadata-only chunk guard: {cid}')

def check_attachments(text,spans,chunk_ranges,uid):
    """All opening metadata must share a chunk with following prose, all
    closing metadata with preceding prose. Stacked headings share a chunk."""
    for a,b,kind,label in spans:
        if kind=='signature':
            target=a-1
            while target>=0 and text[target].isspace(): target-=1
        else:
            target=b
            while True:
                while target<len(text) and text[target].isspace(): target+=1
                covering=next(((lo,hi) for lo,hi,_,_ in spans if lo<=target<hi),None)
                if not covering: break
                target=covering[1]
        first=a+len(text[a:b])-len(text[a:b].lstrip())
        last=b-1
        require(any(lo<=min(first,target) and max(last,target)<hi for lo,hi in chunk_ranges),f'Attachment guard: {uid}: {label}')

def main():
    data=BASE/'data'
    report_raw=(data/'strip_report.json').read_bytes(); report=json.loads(report_raw)
    config_raw=(BASE/'chunking.json').read_bytes(); config=json.loads(config_raw)
    manifest_raw=(BASE/'manifest.json').read_bytes(); manifest=json.loads(manifest_raw)
    require(report['status']=='AMENDED_STAGE1_H1','Stage 1 H1 metadata required')
    require(len(report['units'])==49 and len(report['h1_clean_pins'])==49,'Expected 49 H1 units')
    require(config['initials'] is True,'Initials must remain on')
    maximum=config['max_words']; abbreviations=frozenset(config['abbreviations'])
    require(type(maximum) is int and 0<maximum<=340,'Invalid word ceiling (initial ceiling 340)')
    require(len(report['heading_inventory'])==97 and len(report['run_in_inventory'])==37,'H1 inventory counts')
    require(len(manifest['chronology']['units'])==49,'Manifest chronology count')
    chron={u['unit_id']:u for u in manifest['chronology']['units']}
    chunks=[]; cuts=[]; exemptions=[]; refused={}; counts=Counter(); section_counts={}; hashes={}; section_checks=[]; attachments=[]; all_groups=[]
    provenance={v['gutenberg_number']:v for v in manifest['source_provenance']}
    translators={v['gutenberg_number']:v['translator'] for v in manifest['translation_edition']['print_edition']}
    require({p.stem for p in (data/'text').glob('*.txt')}==set(report['h1_clean_pins']),'Unexpected unit files')
    for unit in report['units']:
        uid=unit['unit_id']; raw=(data/'text'/f'{uid}.txt').read_bytes(); hashes[uid]=sha(raw)
        require(hashes[uid]==unit['clean_sha256']==report['h1_clean_pins'][uid],f'Clean hash mismatch {uid}')
        text=raw.decode('utf-8').rstrip('\n')
        require(words(text)==unit['word_count'],f'Unit words {uid}')
        require(all(chron[uid][k]==unit[k] for k in ('work','date','date_precision','locator')),f'Chronology mismatch {uid}')
        rows=[r for r in report['heading_inventory'] if r['unit_id']==uid]
        require(len(rows)==unit['heading_count'],f'Heading inventory count {uid}')
        independent_boundaries=heading_boundaries(text,rows,uid)
        independent_groups=heading_groups(text,independent_boundaries)
        chosen_boundaries=list(independent_boundaries)
        chosen_groups=heading_groups(text,chosen_boundaries)
        spans=attachment_inventory(text,independent_boundaries,uid)
        edits=attachment_edits(text,spans,uid)
        all_groups.extend(dict(unit=uid,headings=[r['text'] for _,r in g],lf_lines=[r['lf_line'] for _,r in g]) for g in independent_groups if len(g)>1)
        unit_chunks=[]; unit_ranges=[]; section_count=0
        for section,(offset,original,group) in enumerate(section_plan(text,chosen_groups)):
            heading=group[0][1] if group else None
            plain,positions,applied=attach_section(original,offset,edits,uid)
            attachments.extend(applied)
            section_count+=1
            try:
                pieces=split_section(plain,maximum,abbreviations,initials=True)
            except ValueError as e:
                raise ValueError(f'{uid} section {section}: {e}') from e
            local_refused={}
            require(pieces==traced_split(plain,maximum,abbreviations,True,uid,0,local_refused),f'Kit/audit splitter disagreement {uid}')
            for row in local_refused.values():
                row['offset']=positions[row['offset']]
                refused[(uid,row['offset'])]=row
            local=0; reconstructed=[]; section_chunks=[]
            for i,piece in enumerate(pieces):
                cid=f'cj-{uid}-{section:02d}-{i+1:03d}'
                require(plain.startswith(piece,local),f'Offset mismatch {cid}')
                a=positions[local]; local+=len(piece); b=positions[local-1]+1
                check_crossing(uid,a,b,independent_groups)
                check_not_metadata_only(text,a,b,spans,cid)
                unit_ranges.append((a,b))
                reconstructed.append(piece)
                chunk=dict(schema_version=1,chunk_id=cid,figure_id='carl_jung',work=unit['work'],unit=uid,book=uid,section=section,heading=heading['text'] if heading else None,heading_lf_line=heading['lf_line'] if heading else None,part=i+1 if len(pieces)>1 else None,parts_total=len(pieces),locator=unit['locator'],date=unit['date'],date_precision=unit['date_precision'],text=piece,word_count=words(piece),period=manifest['period'],genre=manifest['genre'],translator=translators[unit['source']],speakers=None,source=unit['source'],source_sha256=provenance[unit['source']]['sha256'])
                section_chunks.append(chunk)
                if i+1<len(pieces):
                    gap=re.match(r'\s*',plain[local:])[0]; require(bool(gap),f'Missing split whitespace {cid}'); local+=len(gap); reconstructed.append(gap)
                    row=dict(chunk_id=cid,unit=uid,section=section,offset=b,left=piece.split()[-12:],right=pieces[i+1].split()[:12])
                    if '\n\n' in gap:
                        exemptions.append(dict(row,kind='paragraph',last_token=piece.split()[-1]))
                    else:
                        # Pairwise kit check: the first chunk is the candidate;
                        # the second is exempt as the end of the pair.
                        end_check([(cid,piece),('next',pieces[i+1])],END_ABBREVIATIONS,initials=True)
                        require(piece[-1] in '.!?;',f'Unexpected split {cid}')
                        cuts.append(dict(row,kind='semicolon' if piece[-1]==';' else 'sentence'))
            require(local==len(plain) and ''.join(reconstructed)==plain,f'Exact section reconstruction {uid} {section}')
            require(nonspace('\n\n'.join(c['text'] for c in section_chunks))==nonspace(original),f'Section conservation {uid} {section}')
            unit_chunks.extend(section_chunks)
            section_checks.append(dict(unit=uid,section=section,heading=heading['text'] if heading else None,words=words(plain),chunks=len(section_chunks),sha256=sha(plain.encode('utf-8'))))
        check_attachments(text,spans,unit_ranges,uid)
        require(nonspace('\n\n'.join(c['text'] for c in unit_chunks))==nonspace(text),f'Unit conservation guard: {uid}')
        require(' '.join('\n\n'.join(c['text'] for c in unit_chunks).split())==' '.join(text.split()),f'Unit token conservation: {uid}')
        require(sum(c['word_count'] for c in unit_chunks)==words(text),f'Unit word conservation: {uid}')
        chunks.extend(unit_chunks); counts[uid]=len(unit_chunks); section_counts[uid]=section_count
    require(len(set(c['chunk_id'] for c in chunks))==len(chunks),'Duplicate chunk IDs')
    require(all(0<c['word_count']<=maximum for c in chunks),'Word ceiling')
    require(all(c['work'] and c['unit'] and c['locator'] and c['date'] and c['date_precision'] for c in chunks),'Missing metadata')
    require(sum(c['word_count'] for c in chunks)==sum(u['word_count'] for u in report['units']),'Corpus word conservation')
    payload,digest=serialise(chunks)
    per_work={}
    for work in dict.fromkeys(u['work'] for u in report['units']):
        group=[c for c in chunks if c['work']==work]
        per_work[work]=dict(chunks=len(group),words=sum(c['word_count'] for c in group),word_counts=word_stats(group),first_chunk=group[0],last_chunk=group[-1])
    refused_rows=[refused[k] for k in sorted(refused)]
    # O4: distinguish the known Roman-numeral candidate from a pronoun.
    # At other ceilings, report unclassified new offsets for owner inspection.
    for row in refused_rows:
        row['classification']='roman_numeral' if (row['unit']=='tp-08' and row['left'][-4:]==['are','two','possibilities:','I.'] and row['right'][:3]==['The','man','will']) else 'unclassified'
    pronoun_count=0 if all(r['classification']=='roman_numeral' for r in refused_rows) else None
    result=dict(schema_version=1,total_chunks=len(chunks),unit_count=len(counts),section_count=sum(section_counts.values()),word_counts=word_stats(chunks),p90_method='nearest rank',per_work=per_work,per_unit=dict(counts),sections_per_unit=section_counts,section_checks=section_checks,nonparagraph_splits=cuts,split_counts={k:sum(c['kind']==k for c in cuts) for k in ('sentence','semicolon')},paragraph_end_check_exemptions=exemptions,paragraph_exemption_count=len(exemptions),refused_I_candidates=refused_rows,refused_I_count=len(refused_rows),refused_I_visits=sum(r['visits'] for r in refused_rows),refused_I_pronoun_count=pronoun_count,refused_I_definition='Unique unit offsets after literal I. in sentence candidate scans actually reached by the kit recursion; a lexical I. may also be a roman numeral. Visits count repeated consideration.',clean_sha256=hashes,abbreviations=config['abbreviations'],abbreviation_examples=config['abbreviation_examples'],chunks_sha256=digest,config_sha256=sha(config_raw),manifest_sha256=sha(manifest_raw),strip_report_sha256=sha(report_raw),conservation='Exact attached section reconstruction with its whitespace gaps; joined chunks reproduce original non-whitespace and whitespace-delimited token sequences per unit.',attachment_edits=attachments,attachment_counts=dict(Counter(e['kind'] for e in attachments)),heading_stacks=all_groups,under_40_chunks=[dict(chunk_id=c['chunk_id'],unit=c['unit'],word_count=c['word_count'],text=c['text']) for c in chunks if c['word_count']<40],metadata_only_chunks=0,token_gate='Not run; owner runs locally.')
    (data/'chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (data/'chunk_report.json').write_bytes(json_bytes(result))
    print(f'Chunks: {len(chunks)}; units: {len(counts)}; sections: {sum(section_counts.values())}')
    print(f'Words min/median/p90/max: {result["word_counts"]}')
    for work,v in per_work.items(): print(f'{work}: {v["chunks"]} chunks; {v["words"]} words; {v["word_counts"]}')
    print(f'Nonparagraph splits: {result["split_counts"]}; paragraph exemptions: {len(exemptions)}')
    print(f'Refused literal I. candidates: {len(refused_rows)}; recursive visits: {result["refused_I_visits"]}; confirmed pronoun refusals: {pronoun_count}')
    print(f'Attachments: {len(attachments)}; heading stacks: {len(all_groups)}; chunks under 40: {len(result["under_40_chunks"])}; metadata-only chunks: 0')
    print('Unit hashes, attached section reconstruction, crossing guard, attachment guard, metadata-only guard, conservation and end check: PASS')
    print(f'chunks.jsonl SHA-256: {digest}')

if __name__=='__main__': main()
