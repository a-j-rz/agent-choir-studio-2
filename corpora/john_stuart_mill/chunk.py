"""Chunk verified clean Mill texts from repository root; no model calls."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.chunker import end_check, serialise, split_section, word_stats, words
from corpus_kit.spans import balanced

BASE=Path('corpora/john_stuart_mill')
SOURCES=((34901,'liberty'),(11224,'utilitarianism'),(27083,'subjection'),(5669,'representative'),(10378,'autobiography'),(38138,'socialism'))
# Independent of configuration. Includes every audited abbreviation hazard.
END_ABBREVIATIONS=frozenset(\
('Mr', 'Mrs', 'Dr', 'Prof', 'Rev', 'St', 'Capt', 'Hon', 'etc', 'vol', 'p', 'pp', 'viz', 'cf', 'i.e', 'e.g', 'Col', 'Gen', 'Messrs', 'Gid', 'Sol', 'Esq', 'Wm', 'Mass', 'M', 'Mme', 'Th', 'Quat', 'Mouv', 'ed', 'ch', 'chap', 'c'))
# source, clean file, work, title, genre, locator
UNIT_META = {'liberty-dedication': (34901,
                        'liberty',
                        'On Liberty',
                        'Dedication',
                        'Political and moral philosophy',
                        'On Liberty (1859), Dedication'),
 'liberty-ch01': (34901,
                  'liberty',
                  'On Liberty',
                  'INTRODUCTORY.',
                  'Political and moral philosophy',
                  'On Liberty (1859), Ch. I'),
 'liberty-ch02': (34901,
                  'liberty',
                  'On Liberty',
                  'OF THE LIBERTY OF THOUGHT AND DISCUSSION.',
                  'Political and moral philosophy',
                  'On Liberty (1859), Ch. II'),
 'liberty-ch03': (34901,
                  'liberty',
                  'On Liberty',
                  'OF INDIVIDUALITY, AS ONE OF THE ELEMENTS OF WELL-BEING.',
                  'Political and moral philosophy',
                  'On Liberty (1859), Ch. III'),
 'liberty-ch04': (34901,
                  'liberty',
                  'On Liberty',
                  'OF THE LIMITS TO THE AUTHORITY OF SOCIETY OVER THE INDIVIDUAL.',
                  'Political and moral philosophy',
                  'On Liberty (1859), Ch. IV'),
 'liberty-ch05': (34901,
                  'liberty',
                  'On Liberty',
                  'APPLICATIONS.',
                  'Political and moral philosophy',
                  'On Liberty (1859), Ch. V'),
 'utilitarianism-ch01': (11224,
                         'utilitarianism',
                         'Utilitarianism',
                         'GENERAL REMARKS.',
                         'Political and moral philosophy',
                         'Utilitarianism (1861), Ch. I'),
 'utilitarianism-ch02': (11224,
                         'utilitarianism',
                         'Utilitarianism',
                         'WHAT UTILITARIANISM IS.',
                         'Political and moral philosophy',
                         'Utilitarianism (1861), Ch. II'),
 'utilitarianism-ch03': (11224,
                         'utilitarianism',
                         'Utilitarianism',
                         'OF THE ULTIMATE SANCTION OF THE PRINCIPLE OF UTILITY.',
                         'Political and moral philosophy',
                         'Utilitarianism (1861), Ch. III'),
 'utilitarianism-ch04': (11224,
                         'utilitarianism',
                         'Utilitarianism',
                         'OF WHAT SORT OF PROOF THE PRINCIPLE OF UTILITY IS SUSCEPTIBLE.',
                         'Political and moral philosophy',
                         'Utilitarianism (1861), Ch. IV'),
 'utilitarianism-ch05': (11224,
                         'utilitarianism',
                         'Utilitarianism',
                         'ON THE CONNEXION BETWEEN JUSTICE AND UTILITY.',
                         'Political and moral philosophy',
                         'Utilitarianism (1861), Ch. V'),
 'subjection-ch01': (27083,
                     'subjection',
                     'The Subjection of Women',
                     'Ch. I',
                     'Political and moral philosophy',
                     'Subjection of Women (1869), Ch. I'),
 'subjection-ch02': (27083,
                     'subjection',
                     'The Subjection of Women',
                     'Ch. II',
                     'Political and moral philosophy',
                     'Subjection of Women (1869), Ch. II'),
 'subjection-ch03': (27083,
                     'subjection',
                     'The Subjection of Women',
                     'Ch. III',
                     'Political and moral philosophy',
                     'Subjection of Women (1869), Ch. III'),
 'subjection-ch04': (27083,
                     'subjection',
                     'The Subjection of Women',
                     'Ch. IV',
                     'Political and moral philosophy',
                     'Subjection of Women (1869), Ch. IV'),
 'representative-preface': (5669,
                            'representative',
                            'Considerations on Representative Government',
                            'Preface',
                            'Political and moral philosophy',
                            'Representative Government (1861), Preface'),
 'representative-ch01': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'To What Extent Forms of Government are a Matter of Choice.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. I'),
 'representative-ch02': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'The Criterion of a Good Form of Government.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. II'),
 'representative-ch03': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'That the ideally best Form of Government is Representative Government.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. III'),
 'representative-ch04': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Under what Social Conditions Representative Government is Inapplicable.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. IV'),
 'representative-ch05': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of the Proper Functions of Representative Bodies.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. V'),
 'representative-ch06': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of the Infirmities and Dangers to which Representative Government is Liable.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. VI'),
 'representative-ch07': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of True and False Democracy; Representation of All, and Representation of the Majority only.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. VII'),
 'representative-ch08': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of the Extension of the Suffrage.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. VIII'),
 'representative-ch09': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Should there be Two Stages of Election?',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. IX'),
 'representative-ch10': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of the Mode of Voting.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. X'),
 'representative-ch11': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of the Duration of Parliaments.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XI'),
 'representative-ch12': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Ought Pledges to be Required from Members of Parliament?',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XII'),
 'representative-ch13': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of a Second Chamber.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XIII'),
 'representative-ch14': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of the Executive in a Representative Government.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XIV'),
 'representative-ch15': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of Local Representative Bodies.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XV'),
 'representative-ch16': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of Nationality, as connected with Representative Government.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XVI'),
 'representative-ch17': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of Federal Representative Governments.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XVII'),
 'representative-ch18': (5669,
                         'representative',
                         'Considerations on Representative Government',
                         'Of the Government of Dependencies by a Free State.',
                         'Political and moral philosophy',
                         'Representative Government (1861), Ch. XVIII'),
 'autobiography-ch01': (10378,
                        'autobiography',
                        'Autobiography',
                        'CHILDHOOD AND EARLY EDUCATION',
                        'Autobiography',
                        'Autobiography (1873), Ch. I'),
 'autobiography-ch02': (10378,
                        'autobiography',
                        'Autobiography',
                        "MORAL INFLUENCES IN EARLY YOUTH. MY FATHER'S CHARACTER AND OPINIONS",
                        'Autobiography',
                        'Autobiography (1873), Ch. II'),
 'autobiography-ch03': (10378,
                        'autobiography',
                        'Autobiography',
                        'LAST STAGE OF EDUCATION, AND FIRST OF SELF-EDUCATION',
                        'Autobiography',
                        'Autobiography (1873), Ch. III'),
 'autobiography-ch04': (10378,
                        'autobiography',
                        'Autobiography',
                        'YOUTHFUL PROPAGANDISM. THE "WESTMINSTER REVIEW"',
                        'Autobiography',
                        'Autobiography (1873), Ch. IV'),
 'autobiography-ch05': (10378,
                        'autobiography',
                        'Autobiography',
                        'CRISIS IN MY MENTAL HISTORY. ONE STAGE ONWARD',
                        'Autobiography',
                        'Autobiography (1873), Ch. V'),
 'autobiography-ch06': (10378,
                        'autobiography',
                        'Autobiography',
                        "COMMENCEMENT OF THE MOST VALUABLE FRIENDSHIP OF MY LIFE. MY FATHER'S DEATH. WRITINGS AND "
                        'OTHER PROCEEDINGS UP TO 1840.',
                        'Autobiography',
                        'Autobiography (1873), Ch. VI'),
 'autobiography-ch07': (10378,
                        'autobiography',
                        'Autobiography',
                        'GENERAL VIEW OF THE REMAINDER OF MY LIFE.',
                        'Autobiography',
                        'Autobiography (1873), Ch. VII'),
 'socialism-s01': (38138,
                   'socialism',
                   'Chapters on Socialism',
                   'INTRODUCTORY',
                   'Political and moral philosophy',
                   'Chapters on Socialism (1879), INTRODUCTORY'),
 'socialism-s02': (38138,
                   'socialism',
                   'Chapters on Socialism',
                   'SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY',
                   'Political and moral philosophy',
                   'Chapters on Socialism (1879), SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY'),
 'socialism-s03': (38138,
                   'socialism',
                   'Chapters on Socialism',
                   'THE SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY EXAMINED',
                   'Political and moral philosophy',
                   'Chapters on Socialism (1879), THE SOCIALIST OBJECTIONS TO THE PRESENT ORDER OF SOCIETY EXAMINED'),
 'socialism-s04': (38138,
                   'socialism',
                   'Chapters on Socialism',
                   'THE DIFFICULTIES OF SOCIALISM',
                   'Political and moral philosophy',
                   'Chapters on Socialism (1879), THE DIFFICULTIES OF SOCIALISM'),
 'socialism-s05': (38138,
                   'socialism',
                   'Chapters on Socialism',
                   'THE IDEA OF PRIVATE PROPERTY NOT FIXED BUT VARIABLE',
                   'Political and moral philosophy',
                   'Chapters on Socialism (1879), THE IDEA OF PRIVATE PROPERTY NOT FIXED BUT VARIABLE')}

SEP='       *       *       *       *       *'
MARKER=re.compile(r'(?m)^\[\[unit ([a-z0-9-]+) \| (.+)\]\]\n\n')

def require(ok,message):
    if not ok: raise ValueError(message)

def sha(b): return hashlib.sha256(b).hexdigest()

def parse_units(clean):
    require(clean.endswith('\n') and not clean.endswith('\n\n'),'Clean file ending')
    markers=list(MARKER.finditer(clean));require(markers and markers[0].start()==0,'Missing first unit')
    for i,m in enumerate(markers):
        b=markers[i+1].start() if i+1<len(markers) else len(clean)
        suffix='\n\n' if i+1<len(markers) else '\n'
        region=clean[m.end():b];require(region.endswith(suffix),'Missing unit boundary')
        text=region[:-len(suffix)];require(text and '[[' not in text,'Unexpected structure')
        yield m[1],m[2],text

def glosses(text):
    result=[];pos=0
    while True:
        x=text.find('[Greek:',pos)
        if x<0:return result
        y=balanced(text,x,'[',']',len(text));result.append(text[x:y]);pos=y

def main():
    config_bytes=(BASE/'chunking.json').read_bytes();config=json.loads(config_bytes)
    manifest=json.loads((BASE/'manifest.json').read_bytes());strip=json.loads((BASE/'data/strip_report.json').read_bytes())
    require(manifest['figure_id']=='john_stuart_mill','Manifest figure mismatch')
    require(config['initials'] is True,'Initials protection required')
    maximum=config['max_words'];require(type(maximum) is int and maximum>0,'Invalid max_words')
    abbreviations=frozenset(config['abbreviations']);require(END_ABBREVIATIONS<=abbreviations,'Required abbreviation protection missing')
    provenance=manifest['source_provenance'];require([p['gutenberg_number'] for p in provenance]==[n for n,_ in SOURCES],'Provenance order')
    chronology=manifest['chronology']['units'];require([r['unit_id'] for r in chronology]==list(UNIT_META),'Chronology order')
    dates={r['unit_id']:r for r in chronology};chunks=[];cuts=[];split_sections=[];unit_counts=Counter();work_counts=Counter();clean_hashes={};seen=[];restorations=[];per_work={}
    for (n,name),prov in zip(SOURCES,provenance):
        raw=(BASE/f'data/clean/{name}.txt').read_bytes();clean_hashes[name]=sha(raw)
        sr=strip[name];require(sr['source_sha256']==prov['sha256'] and sr['clean_sha256']==sha(raw),'Clean/pinned source hash mismatch')
        units=list(parse_units(raw.decode('utf-8')));require([u[0] for u in units]==[k for k,v in UNIT_META.items() if v[0]==n],'Unit order/count')
        work_start=len(chunks)
        for uid,label,text in units:
            seen.append(uid);source,_,work,title,genre,locator=UNIT_META[uid];dating=dates[uid]
            require(label==title,'Unit label mismatch')
            year=re.search(r'\((\d{4})\)',locator)[1];require(dating['date']==year and dating['date_precision']=='year','Date mismatch')
            pieces=split_section(text,maximum,abbreviations,initials=True)
            require(' '.join(text.split())==' '.join(' '.join(pieces).split()),f'{uid}: text changed')
            require(len(pieces)<=999,'Chunk ID overflow')
            ids=[f'jsm-{uid}-{i:03d}' for i in range(1,len(pieces)+1)]
            if len(pieces)>1:split_sections.append(dict(section_id=ids[0],unit_id=uid,parts=len(pieces)))
            # The kit strips boundary whitespace. Restore only the seven printed leading
            # spaces of a separator that becomes the first line of a chunk; no re-splitting.
            offset=0
            for i,piece in enumerate(pieces):
                cid=ids[i]
                require(text.startswith(piece,offset),f'{cid}: source offset mismatch')
                offset+=len(piece)
                if i+1<len(pieces):
                    gap=re.match(r'\s+',text[offset:]);require(gap is not None,f'{cid}: missing split whitespace');gap=gap[0]
                    if '\n\n' not in gap:
                        require(piece[-1] in '.!?;',f'{cid}: invalid split')
                        cuts.append(dict(chunk_id=cid,unit_id=uid,kind='semicolon' if piece[-1]==';' else 'sentence',left=piece.split()[-12:],right=pieces[i+1].split()[:12]))
                    if pieces[i+1].startswith(SEP.lstrip()) and gap.endswith('       '):
                        pieces[i+1]='       '+pieces[i+1];restorations.append(ids[i+1]);gap=gap[:-7]
                    offset+=len(gap)
                count=words(piece);require(0<count<=maximum,f'{cid}: word count {count}')
                chunks.append(dict(schema_version=1,chunk_id=cid,figure_id=manifest['figure_id'],work=work,book=uid,section=None,part=None if len(pieces)==1 else i+1,parts_total=len(pieces),locator=locator,text=piece,word_count=count,title=title,date=dating['date'],date_precision=dating['date_precision'],date_label=dating['date_label'],occasion=None,period=dating['date_label'],genre=genre,translator=None,source=source,source_sha256=prov['sha256']))
                unit_counts[uid]+=1;work_counts[work]+=1
            require(offset==len(text),f'{uid}: incomplete consumption')
            # Check EVERY nonfinal chunk, even at paragraph boundaries, with separate fixed list.
            end_check(list(zip(ids,pieces)),END_ABBREVIATIONS,initials=True)
            require(glosses(text)==[g for p in pieces for g in glosses(p)],'Greek gloss split or altered')
            require(text.count(SEP)==sum(p.count(SEP) for p in pieces),'Printed separator altered')
        subset=chunks[work_start:];per_work[name]=dict(chunk_count=len(subset),word_counts=word_stats(subset),largest_chunks=[dict(chunk_id=c['chunk_id'],locator=c['locator'],word_count=c['word_count']) for c in sorted(subset,key=lambda c:(-c['word_count'],c['chunk_id']))[:5]])
    require(seen==list(UNIT_META) and len(seen)==46,'Total unit count/order')
    require(len({c['chunk_id'] for c in chunks})==len(chunks),'Duplicate chunk ID')
    payload,digest=serialise(chunks);stats=word_stats(chunks);counts=Counter(c['kind'] for c in cuts)
    # Detect complete headings and their component title/number paragraphs.
    headings={ ' '.join(p.split()) for v in strip.values() for h in v['headings'] for p in [h['text'],*re.split(r'\n[ \t]*\n',h['text'])] if p.strip()}
    heading_only=[dict(chunk_id=c['chunk_id'],word_count=c['word_count'],text=c['text']) for c in chunks if ' '.join(c['text'].split()) in headings]
    require(not heading_only,f'Heading-only chunks: {heading_only}')
    report=dict(schema_version=1,heading_only_chunks=heading_only,total_chunks=len(chunks),section_count=len(seen),word_counts=stats,p90_method='nearest rank',split_sections=split_sections,chunks_sha256=digest,clean_sha256=clean_hashes,config_sha256=sha(config_bytes),manifest_sha256=sha((BASE/'manifest.json').read_bytes()),per_work=dict(work_counts),per_unit=dict(unit_counts),per_work_stats=per_work,nonparagraph_splits=cuts,separator_indent_restorations=restorations,split_counts={'sentence':counts['sentence'],'semicolon':counts['semicolon']},end_check_passed=True,largest_chunks=[dict(chunk_id=c['chunk_id'],locator=c['locator'],word_count=c['word_count']) for c in sorted(chunks,key=lambda c:(-c['word_count'],c['chunk_id']))[:10]])
    (BASE/'data/chunks.jsonl').write_bytes(payload.encode('utf-8'));(BASE/'data/chunk_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; words min/median/p90/max: {stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Split sections: {", ".join(s["section_id"] for s in split_sections)}')
    print(f'chunks.jsonl SHA-256: {digest}')
    print(f'Nonparagraph splits: {report["split_counts"]}; separator indentation restored: {restorations}')

if __name__=='__main__':main()
