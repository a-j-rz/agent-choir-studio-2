"""Verify pinned Giles transcription and retain only translation paragraphs."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # the repo root, so corpus_kit imports when run as python corpora/<id>/<script>.py
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique  # noqa: E402

BASE = Path('corpora/sun_tzu')
PIN = '934b3b4b8736a0d5d73542085cff419dd3c907250005969216f481c8267af3e8'
ROMANS = 'I II III IV V VI VII VIII IX X XI XII XIII'.split()
SECTIONS = [26,20,18,20,23,34,37,14,45,31,68,22,27]
PARAGRAPHS = [33,25,35,26,31,49,63,30,93,58,132,33,54]
CONTINUATIONS = [1762,1793,2123,2409,3497,8432,8903]
CJK = re.compile(r'[\u3400-\u9fff\uf900-\ufaff\U00020000-\U0002fa1f]')
ASCII = re.compile('[A-Za-z]')
FOOT = re.compile(r'\[\d+\]')
TERMS = ['Ts‘ao Kung','Tu Mu','Mêng Shih','Wang Hsi','Chang Yü','Capt. Calthrop','commentators','Calthrop','Project Gutenberg','CHINESE CONCORDANCE','LAYING PLANS.','Cf. IV. § 6.','The same commentator says:','Always a great point with the Chinese.']
EXCEPTIONS = [
 ('E1','Cf. IV. § 6.',3621,'strip'),
 ('E2','The same commentator says: 網羅之地往必掛綴 “Net-like country, venturing\ninto which you become entangled.”',5784,'strip'),
 ('E3','Always a great point with the Chinese.',7803,'strip'),
 ('E4','  This is called ability to accomplish a thing by sheer cunning.',7807,'keep'),
    ('E5','  Hence it is essential that the converted spy be treated with the\n  utmost liberality.',9014,'keep'),
]
KEEP_EXCEPTIONS = {'E4': ('XI', (62,62)), 'E5': ('XIII', (25,25))}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def flat(text):
    return ' '.join(text.split())


def strip_source(s):
    ledger = Ledger(s)
    start,end = envelope(s)
    a = unique(s,'\n                                I. 計篇\n')+1
    b = unique(s,'\n                          CHINESE CONCORDANCE\n')+1
    require([ledger.line(x) for x in (start,end,a,b)] == [31,13066,1443,9093], 'Envelope or body boundary mismatch')
    def add(x,y,cat):
        # Structural rules select the span. Verify its literal marker exactly once;
        # repeated note lines use surrounding exact text, not an occurrence index.
        left,right=x,y
        while True:
            marker=s[left:right]
            first=s.find(marker)
            if first==left and s.find(marker,left+1)==-1:
                break
            left=max(0,left-80); right=min(len(s),right+80)
        require(unique(s,marker)+x-left==x,f'Marker mismatch LF line {ledger.line(x)}')
        ledger.add(x,y,cat)
        record=ledger.entries[-1][2]
        record['exact_anchor_sha256']=hashlib.sha256(marker.encode('utf-8')).hexdigest()
        record['anchor_context_chars']=[x-left,right-y]
    for x,y,cat in [(0,start,'gutenberg_header'),(start,a,'front_matter'),(b,end,'back_matter'),(end,len(s),'gutenberg_footer')]:
        add(x,y,cat)
    exceptions=[]; special={}; keep_lines={}
    for eid,marker,line,action in EXCEPTIONS:
        x=unique(s,'\n'+marker+'\n',a,b)+1; y=x+len(marker)
        require(ledger.line(x)==line,f'{eid}: LF line {ledger.line(x)}')
        special[x]=(y,eid,action)
        if action=='keep':
            require(eid in KEEP_EXCEPTIONS,f'Unknown keep exception {eid}')
            pos=x
            for raw_line in marker.split('\n'):
                require(raw_line and raw_line[0].isspace(),f'{eid}: expected indented line')
                require(pos not in keep_lines,f'{eid}: overlapping keep exception')
                keep_lines[pos]=(eid,pos+len(raw_line))
                pos+=len(raw_line)+1
        exceptions.append(dict(id=eid,status='PENDING',action=action,category='giles_note_unindented' if action=='strip' else 'translation_indented',lf_line_range=[line,ledger.line(y-1)],marker=marker,non_whitespace_chars=nc(marker),token_count=len(marker.split())))
    lines=list(re.finditer(r'[^\n]*\n',s[a:b])); rows=[(a+m.start(),a+m.end()-1,m[0][:-1]) for m in lines]
    units=[]; runs=[]; continuations=[]; brackets=[]; kept_lines=[]; all_paras=[]; pending=[]; active=None; i=0; kept_indented=[]; section_runs=[]; seen_exceptions=[]
    def finish_run():
        nonlocal pending
        if pending:
            raise ValueError(f'No translation for section run at LF lines {[v[1] for v in pending]}')
    def keep(x,y,text):
        require(units and active is not None,f'No preceding section at LF line {ledger.line(x)}')
        for m in FOOT.finditer(text):
            require(balanced(s,x+m.start(),'[',']',y)==x+m.end(),f'Unbalanced footnote LF line {ledger.line(x)}')
            add(x+m.start(),x+m.end(),'footnote_marker')
        cleaned=FOOT.sub('',text)
        require(not CJK.search(cleaned),f'CJK in kept text LF line {ledger.line(x)}')
        require(not FOOT.search(cleaned),f'Footnote in kept text LF line {ledger.line(x)}')
        for m in re.finditer(r'[\[\]]',cleaned):
            brackets.append(dict(line=ledger.line(x+m.start()),character=m[0],text=cleaned))
        kept_lines.append((ledger.line(x),cleaned))
        return cleaned
    while i<len(rows):
        x,y,t=rows[i]; line=ledger.line(x)
        if not t.strip(): i+=1; continue
        h=re.fullmatch(r'\s*([IVXL]+)\.\s*(.*)',t)
        if h and CJK.match(h[2]) and not ASCII.search(h[2]):
            finish_run(); require(len(units)<13 and h[1]==ROMANS[len(units)],f'Chapter order LF line {line}')
            require(unique(s,'\n'+t+'\n',a-1,b)+1==x,f'Heading marker LF line {line}')
            add(x,y,'chinese_heading'); j=i+1
            while j<len(rows) and not rows[j][2].strip(): j+=1
            tx,ty,title=rows[j]; require(title.strip().isupper(),f'English title LF line {ledger.line(tx)}')
            require(unique(s,'\n'+title+'\n',a,b)+1==tx,f'Title marker LF line {ledger.line(tx)}')
            add(tx,ty,'english_title'); label=title.strip().removesuffix('.').title()
            # Lowercase internal function words in conventional English title case.
            label=' '.join(w.lower() if k and w.lower() in {'by','of','the','and','on'} else w for k,w in enumerate(label.split()))
            units.append(dict(roman=h[1],title=label,heading=t,heading_line=line,english_heading=title,english_heading_line=ledger.line(tx),sections=[],section_lines=[],paragraphs=[]))
            active=None; i=j+1; continue
        if x in special and special[x][2]=='strip':
            stop,eid,_=special[x]; seen_exceptions.append(eid); add(x,stop,'giles_note_unindented'); ledger.entries[-1][2]['exception']=eid
            while i<len(rows) and rows[i][0]<=stop: i+=1
            continue
        m=re.fullmatch(r'(\d+)\. (.+)',t)
        if m:
            require(not ASCII.search(m[2]),f'ASCII in section LF line {line}')
            n=int(m[1]); u=units[-1]; require(n==len(u['sections'])+1,f'Section sequence LF line {line}: {n}')
            u['sections'].append(n); u['section_lines'].append(line); pending.append((n,line)); j=i+1; stop=y
            while j<len(rows):
                cx,cy,ct=rows[j]
                if not ct.strip() or ct[0].isspace() or ASCII.search(ct) or re.match(r'\d+\. ',ct): break
                continuations.append(ledger.line(cx)); stop=cy; j+=1
            add(x,stop,'section_block'); i=j; continue
        if t[0].isspace() and x not in keep_lines:
            add(x,y,'giles_note'); i+=1; continue
        if pending:
            active=(pending[0][0],pending[-1][0]);
            section_runs.append(dict(chapter=units[-1]['roman'],sections=list(active),lines=[v[1] for v in pending]))
            if len(pending)>1: runs.append(dict(chapter=units[-1]['roman'],sections=list(active),lines=[v[1] for v in pending]))
            pending=[]
        j=i; texts=[]; keep_id=keep_lines[x][0] if x in keep_lines else None
        while j<len(rows):
            px,py,pt=rows[j]
            if not pt.strip() or (pt[0].isspace() and px not in keep_lines) or (px in special and special[px][2]=='strip') or re.match(r'\d+\. ',pt): break
            if (keep_lines[px][0] if px in keep_lines else None)!=keep_id: break
            if pt[0].isspace():
                eid,stop=keep_lines[px]
                require(py==stop and (units[-1]['roman'],active)==KEEP_EXCEPTIONS[eid],f'{eid} locator or line mismatch LF line {ledger.line(px)}: {units[-1]["roman"]} {active}')
                kept_indented.append(ledger.line(px))
                if eid not in seen_exceptions: seen_exceptions.append(eid)
            texts.append(keep(px,py,pt)); j+=1
        require(j>i,f'Unclassified LF line {line}')
        para=flat(' '.join(texts)); require(bool(para),f'Empty paragraph LF line {line}')
        units[-1]['paragraphs'].append(dict(sections=list(active),lines=[line,ledger.line(rows[j-1][0])],text=para)); all_paras.append(para); i=j
    finish_run()
    require([u['roman'] for u in units]==ROMANS,'Chapter sequence')
    require([len(u['sections']) for u in units]==SECTIONS,f'Section counts: {[(u["roman"],u["heading_line"],len(u["sections"])) for u in units]}')
    require([len(u['paragraphs']) for u in units]==PARAGRAPHS,f'Paragraph counts: {[(u["roman"],u["heading_line"],len(u["paragraphs"])) for u in units]}')
    require(kept_indented==[7807,9014,9015],f'Kept indented LF lines: {kept_indented}')
    require(seen_exceptions==['E1','E2','E3','E4','E5'],f'Exception coverage: {seen_exceptions}')
    require(continuations==CONTINUATIONS,f'Continuation lines: {continuations}')
    require([r['lines'] for r in runs]==[[1495,1497],[2014,2016]],f'Multi-section runs: {runs}')
    ledger.check_overlap()
    body='\n\n'.join(all_paras)
    # All stripped markers inside excluded spans are counted without double charging.
    foot_counts=Counter()
    for m in FOOT.finditer(s):
        require(balanced(s,m.start(),'[',']',m.end())==m.end(),f'Footnote delimiter LF line {ledger.line(m.start())}')
        category=next((r['category'] for x,y,r in ledger if x<=m.start() and m.end()<=y),'UNSTRIPPED')
        foot_counts[category]+=1
    require('UNSTRIPPED' not in foot_counts,'Unstripped numeric footnote marker')
    counts=Counter(r['category'] for _,_,r in ledger); chars=Counter()
    # Zero standalone spans is a real census result, not an omitted category.
    counts.setdefault('footnote_marker',0); chars.setdefault('footnote_marker',0)
    for x,y,r in ledger: chars[r['category']]+=r['non_whitespace_chars']
    require(counts['giles_note']==4341,f'Giles note count: {counts["giles_note"]}')
    require(len(body.split())==10457,f'Word count: {len(body.split())}')
    inside=[(x,y,r) for x,y,r in ledger if a<=x<y<=b]
    stripped=sum(r['non_whitespace_chars'] for _,_,r in inside)
    diff=nc(s[a:b])-nc(body)-stripped
    require(diff==0,f'Conservation {diff}')
    cursor=a; complement=[]
    for x,y,_ in inside: complement.append(s[cursor:x]); cursor=y
    complement.append(s[cursor:b])
    nonwhite=lambda t: ''.join(c for c in t if not c.isspace())
    require(nonwhite(''.join(complement))==nonwhite(body),'Retained character sequence changed')
    full_stripped=sum(chars.values())
    full_difference=nc(s)-nc(body)-full_stripped
    require(full_difference==0,f'Whole-source conservation {full_difference}')
    terms=list(dict.fromkeys(TERMS+['The seventh volume of']+[u['english_heading'].strip() for u in units]))
    hits={term:[line for line,text in kept_lines if term in text] for term in terms}
    bad=contamination(body,terms); require(not bad,f'Contamination: {[(t,hits[t]) for t in bad]}')
    require(not CJK.search(body) and not FOOT.search(body),'Residual apparatus')
    require('[[' not in body,'Reserved structural marker in translation')
    require(any(r['category']=='giles_note' and r['lf_line_range']==[2890,2890] for _,_,r in ledger),'LF line 2890 not classified as note')
    output=[]; unit_report=[]
    for u in units:
        output.append(f'[[unit {u["roman"]} | {u["title"]}]]')
        for p in u['paragraphs']:
            lo,hi=p['sections']; output.append(f'[[section {lo}-{hi}]] '+p['text'])
        unit_report.append({k:v for k,v in u.items() if k!='paragraphs'} | dict(paragraph_count=len(u['paragraphs']),word_count=sum(len(p['text'].split()) for p in u['paragraphs']),paragraph_locators=[{k:v for k,v in p.items() if k!='text'} for p in u['paragraphs']]))
    clean='\n\n'.join(output)+'\n'
    report=dict(schema_version=1,source_sha256=PIN,envelope_lines=[31,13066],chapter_region_lines=[1443,9092],units=unit_report,section_runs=section_runs,multi_section_runs=runs,continuation_lines=continuations,source_defects=exceptions,exception_ledger=exceptions,kept_indented_lines=kept_indented,brackets=brackets,bracket_count=len(brackets),ledger_counts=dict(counts),ledger_non_whitespace_chars=dict(chars),stripped_spans=[r for _,_,r in ledger],footnote_markers_by_category=dict(foot_counts),footnote_marker_standalone_spans=counts.get('footnote_marker',0),whole_source_conservation=dict(source_non_whitespace_chars=nc(s),clean_non_whitespace_chars=nc(body),stripped_non_whitespace_chars=full_stripped,difference=full_difference),conservation=dict(source_non_whitespace_chars=nc(s[a:b]),clean_non_whitespace_chars=nc(body),stripped_non_whitespace_chars=stripped,difference=diff,structural_non_whitespace_chars=nc(clean)-nc(body)),retained_character_sequence_passed=True,contamination=dict(passed=True,counts={t:body.count(t) for t in terms},lines=hits,cjk_count=0,numeric_footnote_count=0),word_count=len(body.split()),clean_sha256=hashlib.sha256(clean.encode()).hexdigest())
    return clean,report


def main():
    path=BASE/'data/raw/pg66706.txt'; s=load_pinned(path,PIN,BASE/'fetch.sh')
    require(path.stat().st_size==564467,'Raw byte count')
    require(b'\r\n' in path.read_bytes() and '\r' not in s,'Expected CRLF source')
    clean,report=strip_source(s)
    manifest=json.loads((BASE/'manifest.json').read_text(encoding='utf-8'))
    require(manifest['source_provenance'][0]['sha256']==PIN,'Manifest pin')
    require(manifest['exclusions']==[f'pg66706: {k}: {v} spans' for k,v in report['ledger_counts'].items()],'Manifest exclusions')
    dest=BASE/'data/clean'; dest.mkdir(parents=True,exist_ok=True)
    (dest/'art_of_war.txt').write_bytes(clean.encode('utf-8'))
    (BASE/'data/strip_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(f'Source SHA-256: {PIN}')
    print(f'Chapters: {len(report["units"])}; sections: {sum(SECTIONS)}; paragraphs: {sum(PARAGRAPHS)}; words: {report["word_count"]}')
    print(f'Ledger: {report["ledger_counts"]}')
    print(f'Conservation: {report["conservation"]}')
    print(f'Clean SHA-256: {report["clean_sha256"]}')

if __name__=='__main__': main()
