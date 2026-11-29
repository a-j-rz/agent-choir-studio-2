"""Chunk verified clean Douglass texts from repository root, with no model calls."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.chunker import end_check, serialise, split_section, word_stats, words  # noqa: E402

BASE = Path('corpora/frederick_douglass')
# Independent of the configuration used to select boundaries.
END_ABBREVIATIONS = frozenset(('Mr','Mrs','Dr','Prof','Rev','St','Capt','Hon','etc','vol','p','pp','viz','cf','i.e','e.g','Col','Gen','Messrs','Gid','Sol','Esq','Wm','Mass'))
LOUISVILLE = ('THE LABOR QUESTION', 'THE ORDER SYSTEM', 'EDUCATION', 'FREEDMEN’S BANK',
              'BOUNTY AND PENSION LAWS', 'CIVIL RIGHTS', 'POLITICAL EQUALITY', 'POLITICAL AMBITION')
SOURCES = ((202,'bondage'),(67919,'addresses'),(99,'articles'))
# code, work, title, genre, occasion, locator (authorised unit table)
UNIT_META = {'bondage-letter': ('let',
                    'My Bondage and My Freedom',
                    'Letter to the Editor',
                    'Letter',
                    'Letter to the Editor, Rochester, N.Y., 2 July 1855',
                    'Bondage (1855), Letter to the Editor, 2 Jul 1855'),
 'bondage-01': ('ch01', 'My Bondage and My Freedom', 'Childhood', 'Autobiography', None, 'Bondage (1855), Ch. I'),
 'bondage-02': ('ch02', 'My Bondage and My Freedom', 'Removed from My First Home', 'Autobiography', None, 'Bondage (1855), Ch. II'),
 'bondage-03': ('ch03', 'My Bondage and My Freedom', 'Parentage', 'Autobiography', None, 'Bondage (1855), Ch. III'),
 'bondage-04': ('ch04',
                'My Bondage and My Freedom',
                'A General Survey of the Slave Plantation',
                'Autobiography',
                None,
                'Bondage (1855), Ch. IV'),
 'bondage-05': ('ch05',
                'My Bondage and My Freedom',
                'Gradual Initiation to the Mysteries of Slavery',
                'Autobiography',
                None,
                'Bondage (1855), Ch. V'),
 'bondage-06': ('ch06',
                'My Bondage and My Freedom',
                'Treatment of Slaves on Lloyd’s Plantation',
                'Autobiography',
                None,
                'Bondage (1855), Ch. VI'),
 'bondage-07': ('ch07', 'My Bondage and My Freedom', 'Life in the Great House', 'Autobiography', None, 'Bondage (1855), Ch. VII'),
 'bondage-08': ('ch08', 'My Bondage and My Freedom', 'A Chapter of Horrors', 'Autobiography', None, 'Bondage (1855), Ch. VIII'),
 'bondage-09': ('ch09', 'My Bondage and My Freedom', 'Personal Treatment', 'Autobiography', None, 'Bondage (1855), Ch. IX'),
 'bondage-10': ('ch10', 'My Bondage and My Freedom', 'Life in Baltimore', 'Autobiography', None, 'Bondage (1855), Ch. X'),
 'bondage-11': ('ch11',
                'My Bondage and My Freedom',
                '“A Change Came O’er the Spirit of My Dream”',
                'Autobiography',
                None,
                'Bondage (1855), Ch. XI'),
 'bondage-12': ('ch12', 'My Bondage and My Freedom', 'Religious Nature Awakened', 'Autobiography', None, 'Bondage (1855), Ch. XII'),
 'bondage-13': ('ch13',
                'My Bondage and My Freedom',
                'The Vicissitudes of Slave Life',
                'Autobiography',
                None,
                'Bondage (1855), Ch. XIII'),
 'bondage-14': ('ch14',
                'My Bondage and My Freedom',
                'Experience in St. Michael’s',
                'Autobiography',
                None,
                'Bondage (1855), Ch. XIV'),
 'bondage-15': ('ch15', 'My Bondage and My Freedom', 'Covey, the Negro Breaker', 'Autobiography', None, 'Bondage (1855), Ch. XV'),
 'bondage-16': ('ch16',
                'My Bondage and My Freedom',
                'Another Pressure of the Tyrant’s Vice',
                'Autobiography',
                None,
                'Bondage (1855), Ch. XVI'),
 'bondage-17': ('ch17', 'My Bondage and My Freedom', 'The Last Flogging', 'Autobiography', None, 'Bondage (1855), Ch. XVII'),
 'bondage-18': ('ch18',
                'My Bondage and My Freedom',
                'New Relations and Duties',
                'Autobiography',
                None,
                'Bondage (1855), Ch. XVIII'),
 'bondage-19': ('ch19', 'My Bondage and My Freedom', 'The Run-Away Plot', 'Autobiography', None, 'Bondage (1855), Ch. XIX'),
 'bondage-20': ('ch20', 'My Bondage and My Freedom', 'Apprenticeship Life', 'Autobiography', None, 'Bondage (1855), Ch. XX'),
 'bondage-21': ('ch21', 'My Bondage and My Freedom', 'My Escape from Slavery', 'Autobiography', None, 'Bondage (1855), Ch. XXI'),
 'bondage-22': ('ch22', 'My Bondage and My Freedom', 'Liberty Attained', 'Autobiography', None, 'Bondage (1855), Ch. XXII'),
 'bondage-23': ('ch23',
                'My Bondage and My Freedom',
                'Introduced to the Abolitionists',
                'Autobiography',
                None,
                'Bondage (1855), Ch. XXIII'),
 'bondage-24': ('ch24',
                'My Bondage and My Freedom',
                'Twenty-One Months in Great Britain',
                'Autobiography',
                None,
                'Bondage (1855), Ch. XXIV'),
 'bondage-25': ('ch25', 'My Bondage and My Freedom', 'Various Incidents', 'Autobiography', None, 'Bondage (1855), Ch. XXV'),
 'bondage-app-01': ('a01',
                    'My Bondage and My Freedom',
                    'Reception Speech',
                    'Speech',
                    'Reception speech, Finsbury Chapel, Moorfields, England, 12 May 1846',
                    'Bondage (1855), Appendix — Reception Speech, Finsbury Chapel, 12 May 1846'),
 'bondage-app-02': ('a02',
                    'My Bondage and My Freedom',
                    'Letter to His Old Master',
                    'Letter',
                    'Public letter to Thomas Auld, September 1848',
                    'Bondage (1855), Appendix — Letter to His Old Master, Sep 1848'),
 'bondage-app-03': ('a03',
                    'My Bondage and My Freedom',
                    'The Nature of Slavery',
                    'Lecture',
                    'Lecture on slavery, Rochester, 1 December 1850',
                    'Bondage (1855), Appendix — The Nature of Slavery, Rochester, 1 Dec 1850'),
 'bondage-app-04': ('a04',
                    'My Bondage and My Freedom',
                    'Inhumanity of Slavery',
                    'Lecture',
                    'Lecture on slavery, Rochester, 8 December 1850',
                    'Bondage (1855), Appendix — Inhumanity of Slavery, Rochester, 8 Dec 1850'),
 'bondage-app-05': ('a05',
                    'My Bondage and My Freedom',
                    'What to the Slave Is the Fourth of July?',
                    'Oration',
                    'Oration, Rochester, 5 July 1852',
                    'Bondage (1855), Appendix — What to the Slave Is the Fourth of July?, Rochester, 5 Jul 1852'),
 'bondage-app-06': ('a06',
                    'My Bondage and My Freedom',
                    'The Internal Slave Trade',
                    'Oration',
                    'Oration, Rochester, 5 July 1852',
                    'Bondage (1855), Appendix — The Internal Slave Trade, Rochester, 5 Jul 1852'),
 'bondage-app-07': ('a07',
                    'My Bondage and My Freedom',
                    'The Slavery Party',
                    'Speech',
                    'Speech before the A. A. S. Society, New York, May 1853',
                    'Bondage (1855), Appendix — The Slavery Party, New York, May 1853'),
 'bondage-app-08': ('a08',
                    'My Bondage and My Freedom',
                    'The Anti-Slavery Movement',
                    'Lecture',
                    'Lecture before various anti-slavery bodies, winter of 1855',
                    'Bondage (1855), Appendix — The Anti-Slavery Movement, winter 1855'),
 'addresses-1883': ('adr1883',
                    'Three Addresses',
                    'Address to the People of the United States',
                    'Address',
                    'Address of the Convention of Colored Men, Louisville, Ky., delivered by Douglass, 24 September 1883',
                    'Three Addresses — Louisville, 24 Sep 1883'),
 'addresses-1885': ('adr1885',
                    'Three Addresses',
                    'Address on the 23rd Anniversary of Emancipation in the District of Columbia',
                    'Address',
                    'Address on the 23rd anniversary of emancipation in the District of Columbia, Washington, D.C., 1885',
                    'Three Addresses — Washington, 1885'),
 'addresses-1886': ('adr1886',
                    'Three Addresses',
                    'Address on the 24th Anniversary of Emancipation in the District of Columbia',
                    'Address',
                    'Address on the 24th anniversary of emancipation in the District of Columbia, Washington, D.C., 1886',
                    'Three Addresses — Washington, 1886'),
 'article-1881': ('art1881',
                  'My Escape from Slavery',
                  'My Escape from Slavery',
                  'Essay',
                  'Article, The Century Illustrated Magazine, November 1881',
                  'Century (Nov 1881) — My Escape from Slavery'),
 'article-1866': ('art1866',
                  'Reconstruction',
                  'Reconstruction',
                  'Essay',
                  'Article, Atlantic Monthly, December 1866',
                  'Atlantic Monthly (Dec 1866) — Reconstruction')}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parse_units(clean):
    require(clean.endswith('\n') and not clean.endswith('\n\n'), 'Invalid clean file ending')
    units=[]; current=None
    for p in clean[:-1].split('\n\n'):
        require(p and p==' '.join(p.split()), f'Noncanonical clean paragraph: {p[:60]!r}')
        if p.startswith('[['):
            m=re.fullmatch(r'\[\[unit ([a-z0-9-]+) \| (.+)\]\]',p)
            if m:
                current=dict(unit_id=m[1],label=m[2],segments=[(None,[])])
                units.append(current)
            else:
                m=re.fullmatch(r'\[\[section (.+)\]\]',p)
                require(m is not None and current is not None and current['unit_id']=='addresses-1883',f'Invalid structural marker: {p}')
                current['segments'].append((m[1],[]))
        else:
            require(current is not None,'Body before first unit')
            current['segments'][-1][1].append(p)
    for u in units:
        uid=u['unit_id']; segments=u['segments']
        expected=[None,*LOUISVILLE] if uid=='addresses-1883' else [None]
        require([section for section,_ in segments]==expected,f'{uid}: section sequence')
        require(all(body for _,body in segments),f'{uid}: empty section')
        require(uid in UNIT_META and u['label']==UNIT_META[uid][2],f'{uid}: unit label mismatch')
    return units


def main():
    config_bytes=(BASE/'chunking.json').read_bytes()
    config=json.loads(config_bytes); manifest=json.loads((BASE/'manifest.json').read_bytes())
    require(config['initials'] is True,'Initials protection must be enabled')
    maximum=config['max_words']; require(type(maximum) is int and maximum>0,'Invalid max_words')
    abbreviations=frozenset(config['abbreviations'])
    require(manifest['figure_id']=='frederick_douglass','Manifest figure mismatch')
    provenance=manifest['source_provenance']
    require([p['gutenberg_number'] for p in provenance]==[n for n,_ in SOURCES],'Provenance order')
    chrono=manifest['chronology']['units']
    require([r['unit_id'] for r in chrono]==list(UNIT_META),'Manifest chronology order or count')
    date_by_unit={r['unit_id']:r for r in chrono}
    chunks=[]; split_sections=[]; cuts=[]; paragraph_end_abbreviations=[]; unit_counts=Counter(); work_counts=Counter()
    clean_hashes={}; louisville_counts=[]; section_count=0; observed_units=[]
    expected_by_source={202:[u for u in UNIT_META if u.startswith('bondage-')],
                        67919:[u for u in UNIT_META if u.startswith('addresses-')],
                        99:[u for u in UNIT_META if u.startswith('article-')]}
    for (n,name),prov in zip(SOURCES,provenance):
        raw=(BASE/f'data/clean/{name}.txt').read_bytes()
        clean_hashes[name]=hashlib.sha256(raw).hexdigest()
        units=parse_units(raw.decode('utf-8'))
        require([u['unit_id'] for u in units]==expected_by_source[n],f'pg{n}: unit order or count')
        for u in units:
            uid=u['unit_id']; observed_units.append(uid)
            code,work,title,genre,occasion,base_locator=UNIT_META[uid]
            dating=date_by_unit[uid]; seq=0; unit_pieces=[]; unit_texts=[]
            for section,body in u['segments']:
                section_count+=1; text='\n\n'.join(body); unit_texts.append(text)
                try:
                    pieces=split_section(text,maximum,abbreviations,initials=True)
                except ValueError as exc:
                    raise ValueError(f'{uid}, section {section!r}: {exc}') from exc
                require(' '.join(text.split())==' '.join(' '.join(pieces).split()),f'{uid}: section text changed')
                start_id=f'fd-{code}-{seq+1:03d}'
                if len(pieces)>1:
                    split_sections.append(dict(section_id=start_id,unit_id=uid,section=section,parts=len(pieces)))
                if uid=='addresses-1883':
                    louisville_counts.append(dict(section=section,chunk_count=len(pieces)))
                offset=0
                for i,piece in enumerate(pieces,1):
                    seq+=1; cid=f'fd-{code}-{seq:03d}'
                    require(seq<=999,f'{uid}: three-digit chunk ID overflow')
                    require(text.startswith(piece,offset),f'Offset mismatch {cid}')
                    offset+=len(piece)
                    if i<len(pieces):
                        match=re.match(r'\s+',text[offset:])
                        require(match is not None,f'Missing whitespace at split {cid}')
                        gap=match[0]; offset+=len(gap)
                        if '\n\n' not in gap:
                            require(piece[-1] in '.!?;',f'Unknown boundary {cid}')
                            kind='semicolon' if piece[-1]==';' else 'sentence'
                            cuts.append(dict(chunk_id=cid,kind=kind,left=piece.split()[-12:],right=pieces[i].split()[:12]))
                            end_check([(cid,piece), ('next',pieces[i])],END_ABBREVIATIONS,initials=True)
                        elif piece.split()[-1].removesuffix('.') in END_ABBREVIATIONS:
                            paragraph_end_abbreviations.append(dict(chunk_id=cid,left=piece.split()[-12:]))
                    count=words(piece)
                    require(0<count<=maximum,f'{cid}: word count {count}')
                    locator=base_locator+(f' — {section}' if section is not None else '')
                    chunks.append(dict(schema_version=1,chunk_id=cid,figure_id=manifest['figure_id'],work=work,book=uid,section=section,part=None if len(pieces)==1 else i,parts_total=len(pieces),locator=locator,text=piece,word_count=count,title=title,date=dating['date'],date_precision=dating['date_precision'],date_label=dating['date_label'],occasion=occasion,period=dating['date_label'],genre=genre,translator=None,source=n,source_sha256=prov['sha256']))
                    unit_pieces.append((cid,piece)); unit_counts[uid]+=1; work_counts[work]+=1
                require(offset==len(text),f'{uid}: section not completely consumed')
            require(' '.join(' '.join(unit_texts).split())==' '.join(' '.join(t for _,t in unit_pieces).split()),f'{uid}: unit text changed')
    require(observed_units==list(UNIT_META) and len(observed_units)==39,'Total unit order/count')
    require(section_count==47,'Total chunking regions')
    require(len({c['chunk_id'] for c in chunks})==len(chunks),'Duplicate chunk ID')
    payload,payload_sha=serialise(chunks); stats=word_stats(chunks)
    counts=Counter(c['kind'] for c in cuts)
    report=dict(schema_version=1,total_chunks=len(chunks),section_count=section_count,word_counts=stats,p90_method='nearest rank',split_sections=split_sections,chunks_sha256=payload_sha,clean_sha256=clean_hashes,config_sha256=hashlib.sha256(config_bytes).hexdigest(),per_work=dict(work_counts),per_unit=dict(unit_counts),per_louisville_section=louisville_counts,nonparagraph_splits=cuts,paragraph_end_abbreviations=paragraph_end_abbreviations,split_counts={'sentence':counts['sentence'],'semicolon':counts['semicolon']})
    (BASE/'data/chunks.jsonl').write_bytes(payload.encode('utf-8'))
    (BASE/'data/chunk_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(f'Chunks: {len(chunks)}; words min/median/p90/max: {stats["min"]}/{stats["median"]:g}/{stats["p90"]}/{stats["max"]}')
    print(f'Split sections: {", ".join(s["section_id"] for s in split_sections)}')
    print(f'chunks.jsonl SHA-256: {report["chunks_sha256"]}')
    print(f'Nonparagraph splits: {report["split_counts"]}')


if __name__=='__main__':
    main()
