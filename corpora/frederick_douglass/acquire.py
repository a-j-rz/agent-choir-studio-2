"""Verify pinned Douglass sources and strip the authorised spans, from repo root."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.source import envelope, load_pinned  # noqa: E402
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique  # noqa: E402

BASE = Path('corpora/frederick_douglass')
SOURCES = {
    202: ('bondage', 'd47cded1b5f559155f05184c353ea8dc51a15d15c37efc6a5eaa62930a8cf5f2', 798777),
    67919: ('addresses', '8bd0cd632c83b4071a4cb5b7ed4f715ae5fe451e4d5fb771a0c4999d4e31b2ca', 184832),
    99: ('articles', '4368565a5aef33e7842e674fcd7608ae9fd5d885f28543fae6df6cce3b0c5a89', 66518),
}
ROMANS = 'I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII XXIV XXV'.split()
CHAPTER_TITLES = (
    'Childhood', 'Removed from My First Home', 'Parentage',
    'A General Survey of the Slave Plantation', 'Gradual Initiation to the Mysteries of Slavery',
    'Treatment of Slaves on Lloyd’s Plantation', 'Life in the Great House', 'A Chapter of Horrors',
    'Personal Treatment', 'Life in Baltimore', '“A Change Came O’er the Spirit of My Dream”',
    'Religious Nature Awakened', 'The Vicissitudes of Slave Life', 'Experience in St. Michael’s',
    'Covey, the Negro Breaker', 'Another Pressure of the Tyrant’s Vice', 'The Last Flogging',
    'New Relations and Duties', 'The Run-Away Plot', 'Apprenticeship Life', 'My Escape from Slavery',
    'Liberty Attained', 'Introduced to the Abolitionists', 'Twenty-One Months in Great Britain', 'Various Incidents',
)
APPENDIX = (
    ('RECEPTION SPEECH 10. At Finsbury Chapel', '1846', 'Reception Speech'),
    ('LETTER TO HIS OLD MASTER. 11.', None, 'Letter to His Old Master'),
    ('THE NATURE OF SLAVERY. Extract from', 'December 1, 1850', 'The Nature of Slavery'),
    ('INHUMANITY OF SLAVERY. Extract from', 'December 8, 1850', 'Inhumanity of Slavery'),
    ('WHAT TO THE SLAVE IS THE FOURTH OF JULY?. Extract', 'Rochester, July 5, 1852', 'What to the Slave Is the Fourth of July?'),
    ('THE INTERNAL SLAVE TRADE. Extract from', '5, 1852', 'The Internal Slave Trade'),
    ('THE SLAVERY PARTY. Extract from', 'Society, in New York, May, 1853.', 'The Slavery Party'),
    ('THE ANTI-SLAVERY MOVEMENT. Extracts from', 'Anti-Slavery Bodies, in the Winter of 1855.', 'The Anti-Slavery Movement'),
)
ADDRESS_TITLES = (
    'Address to the People of the United States',
    'Address on the 23rd Anniversary of Emancipation in the District of Columbia',
    'Address on the 24th Anniversary of Emancipation in the District of Columbia',
)
LOUISVILLE = (
    'THE LABOR QUESTION.', 'THE ORDER SYSTEM.', 'EDUCATION.', 'FREEDMEN’S BANK.',
    'BOUNTY AND PENSION LAWS.', 'CIVIL RIGHTS.', 'POLITICAL EQUALITY.', 'POLITICAL AMBITION.',
)
EXPECTED = {
    202: dict(chapter_heading=25, synopsis=25, note_marker=4, sic=27, appendix_heading=8,
              framing=1, other_speaker=1, editors_preface=2, letter_dateline=1,
              letter_signature=1, introduction=1, part_title=1, footnotes_section=1, title_matter=1),
    67919: dict(address_heading=3, framing=4, other_speaker=1, section_heading=8, title_matter=1),
    99: dict(citation_line=2, article_title=2, sic=1, title_matter=1),
}
UNIT_COUNTS = {202: 34, 67919: 3, 99: 2}
CONTAMINATION = (
    '(return)', '(sic)', '[sic]', 'EDITOR’S PREFACE', 'M’CUNE', 'GREGORY', 'Gregory’s',
    'Campbell’s Reply', 'FOOTNOTES', 'Illustration', 'Gutenberg', 'Extract from', 'Extracts from',
    'following remarks', 'spoke as follows', 'loud cheers', 'Douglass, Frederick.', 'CONTENTS',
    'Contents', 'LIFE as a FREEMAN', 'Know all men', 'COLERIDGE', 'GERRIT SMITH', 'Vale!', 'CHAPTER',
)
NOTE_MARKERS = (
    (18, 6, 'Handy Caldwell, and Sandy Jenkins. 6'),
    (22, 7, 'Mr. Ruggles 7 was the first officer'),
    (24, 8, 'placed the papers 8 of my manumission'),
    (24, 9, '_London Universe_, at the time. 9'),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def flat(text):
    return ' '.join(text.split())


def paragraphs(text):
    return [flat(p) for p in re.split(r'\n[ \t]*\n', text) if p.strip()]


def strip_source(n, s):
    start, end = envelope(s)
    require(start < end and '[[' not in s[start:end], f'Envelope/reserved marker: pg{n}')
    ledger = Ledger(s)
    units, headings, synopses, sic_contexts, defects, notes = [], [], {}, [], [], []
    basis = {}
    note_marker_records, sic_already_stripped = [], []
    raw_sic_count = 0

    def loc(marker, lo=start, hi=end):
        return unique(s, marker, lo, hi)

    def line_marker(marker, lo=start, hi=end):
        p = loc('\n' + marker + '\n', lo, hi) + 1
        return p, p + len(marker)

    def para(a, hi):
        require(a < hi and not s[a].isspace(), f'Paragraph start at LF line {ledger.line(a)}')
        m = re.search(r'\n[ \t]*\n', s[a:hi])
        b = a + m.start() if m else hi
        b = a + len(s[a:b].rstrip())
        require(loc(s[a:b], a, hi) == a, f'Paragraph not unique at LF line {ledger.line(a)}')
        return b

    def next_para(a, hi):
        m = re.search(r'\S', s[a:hi])
        require(m is not None, f'Missing next paragraph after LF line {ledger.line(a)}')
        p = a + m.start()
        require('\n\n' in s[a:p], f'No paragraph gap after LF line {ledger.line(a)}')
        return p, para(p, hi)

    def add(a, b, category):
        require(start <= a < b <= end, f'Invalid region: pg{n} {category}')
        ledger.add(a, b, category)

    def gap(a, b):
        require(a <= b and not s[a:b].strip(), f'Unexpected text in gap, LF lines {ledger.line(a)}-{ledger.line(b)}: {s[a:b][:120]!r}')

    def unit(uid, title, a, b, date_basis, sections=()):
        require(start <= a < b <= end, f'Invalid unit {uid}')
        units.append(dict(unit_id=uid, label=title, start=a, end=b, sections=sections))
        basis[uid] = date_basis

    def record_heading(a, b, category, uid=None):
        headings.append(dict(category=category, unit_id=uid, text=s[a:b], lf_line_range=[ledger.line(a), ledger.line(b-1)]))

    if n == 202:
        pre, pre_heading_end = line_marker('EDITOR’S PREFACE')
        dat, dat_end = line_marker('ROCHESTER, N. Y. _July_ 2, 1855.', pre, end)
        letter = loc('DEAR FRIEND: I have long entertained', dat_end, end)
        sig, sig_end = line_marker('FREDERICK DOUGLASS', letter, end)
        intro, intro_heading_end = line_marker('INTRODUCTION', sig_end, end)
        intro_end = loc('JAMES M’CUNE SMITH', intro, end) + len('JAMES M’CUNE SMITH')
        first = loc('\nCHAPTER I. _Childhood_\n', intro_end, end) + 1
        pre_end = loc('such a work:', pre, dat) + len('such a work:')
        letter_end = loc('so enthusiastically anticipate.', letter, sig) + len('so enthusiastically anticipate.')
        post = loc('There was little necessity', sig_end, intro)
        _, post_end = line_marker('EDITOR', post, intro)
        for a,b in ((pre_end,dat),(dat_end,letter),(letter_end,sig),(sig_end,post),(post_end,intro),(intro_end,first)):
            gap(a,b)
        add(start,pre,'title_matter'); add(pre,pre_end,'editors_preface')
        add(dat,dat_end,'letter_dateline'); add(sig,sig_end,'letter_signature')
        add(post,post_end,'editors_preface'); add(intro,intro_end,'introduction')
        record_heading(pre,pre_heading_end,'editors_preface')
        record_heading(intro,intro_heading_end,'introduction')
        for num,context in enumerate(('eloquence a prodigy.” 1', 'gentlewomen of England 2 were',
                                      'contributed to their support. 3 It had almost been given up',
                                      'lowest forms of organic life, 4 and passing through every',
                                      'New York. An eye witness 5 describes the crowded and most intelligent'),1):
            p=loc(context,intro,intro_end)+unique(context,f' {num}')
            note_marker_records.append(dict(number=num,lf_line=ledger.line(p),context=context,covered_by='introduction'))
        unit('bondage-letter','Letter to the Editor',letter,letter_end,s[dat:dat_end])
        foot, foot_heading_end = line_marker('FOOTNOTES', first, end)
        record_heading(foot,foot_heading_end,'footnotes_section')
        app_starts = [loc(m, first, foot) for m,_,_ in APPENDIX]
        require(app_starts == sorted(app_starts), 'Appendix heading order')
        part, part_end = line_marker('LIFE as a FREEMAN',first,app_starts[0])
        add(part,part_end,'part_title'); record_heading(part,part_end,'part_title')
        chapters = [line_marker(f'CHAPTER {r}. _{title}_', intro_end, app_starts[0]) for r,title in zip(ROMANS,CHAPTER_TITLES)]
        detected = re.findall(r'(?m)^CHAPTER [IVX]+\. _.*_$', s[first:app_starts[0]])
        require(detected == [s[a:b] for a,b in chapters], f'Chapter sequence/count: {detected!r}')
        require(chapters[20][1] < part < part_end < chapters[21][0], 'Part title placement')
        gap(part_end,chapters[21][0])
        chapter_units = {}
        for i, ((a,h),title) in enumerate(zip(chapters,CHAPTER_TITLES),1):
            b = part if i == 21 else chapters[i][0] if i < 25 else app_starts[0]
            uid = f'bondage-{i:02d}'
            add(a,h,'chapter_heading'); record_heading(a,h,'chapter_heading',uid)
            x,y = next_para(h,b)
            synopsis = s[x:y]
            # The next paragraph is the synopsis; italic titles and the specified sic are exempt from capitals.
            check = re.sub(r'_[^_]+_', '', synopsis).replace('CAPTAN(sic)', 'CAPTAN')
            require(check.isupper(), f'{uid}: synopsis not all capitals outside italic titles: {synopsis!r}')
            add(x,y,'synopsis'); synopses[uid] = synopsis[:60]
            record_heading(x,y,'synopsis',uid)
            unit(uid,title,a,b,'Publication, 1855.')
            chapter_units[i] = (y,b)
        for chapter,num,context in NOTE_MARKERS:
            lo,hi = chapter_units[chapter]
            p = loc(context,lo,hi)
            token = f' {num}'
            x = p + unique(context,token)
            add(x,x+len(token),'note_marker')
            note_marker_records.append(dict(number=num,unit_id=f'bondage-{chapter:02d}',lf_line=ledger.line(x),context=context,covered_by='note_marker'))
        camp, camp_heading_end = line_marker('Dr. Campbell’s Reply',app_starts[0],app_starts[1])
        record_heading(camp,camp_heading_end,'other_speaker')
        camp_end = loc('back a gentleman.',camp,app_starts[1])+len('back a gentleman.')
        gap(camp_end,app_starts[1]); add(camp,camp_end,'other_speaker')
        for i, (a,(_,date,title)) in enumerate(zip(app_starts,APPENDIX),1):
            uid = f'bondage-app-{i:02d}'
            b = camp if i == 1 else app_starts[i] if i < 8 else foot
            h = para(a,b)
            if date is not None:
                x,y = next_para(h,b)
                require(loc('\n'+date+'\n',h,b)+1 == x and s[x:y] == date, f'{uid}: date paragraph mismatch')
                h=y
            add(a,h,'appendix_heading'); record_heading(a,h,'appendix_heading',uid)
            if i in (1,2):
                marker=APPENDIX[i-1][0]; number=i+9
                p=loc(marker,a,h)+unique(marker,f' {number}.')
                note_marker_records.append(dict(number=number,unit_id=uid,lf_line=ledger.line(p),context=marker,covered_by='appendix_heading'))
            unit(uid,title,a,b,flat(s[a:h]))
            if i == 1:
                x = loc('Mr. Douglass rose amid loud cheers, and said: I feel exceedingly glad',h,b)
                gap(h,x)
                add(x,x+len('Mr. Douglass rose amid loud cheers, and said: '),'framing')
        require([r['number'] for r in note_marker_records]==list(range(1,12)),'Footnote marker sequence')
        # Validate all return-note bodies before stripping the entire section.
        found = list(re.finditer(r'(?m)^(\d+) \(return\) \[',s[foot:end]))
        require([int(m[1]) for m in found] == list(range(1,12)), f'Footnote sequence: {[m[1] for m in found]}')
        cursor = foot+len('FOOTNOTES')
        for i,m in enumerate(found):
            x=loc('\n'+m[0],foot,end)+1
            gap(cursor,x)
            limit=foot+found[i+1].start() if i+1<len(found) else end
            y=balanced(s,x+len(m[0])-1,'[',']',limit)
            notes.append(dict(number=i+1,lf_line_range=[ledger.line(x),ledger.line(y-1)],blank_lines='\n\n' in s[x:y],non_whitespace_chars=nc(s[x:y])))
            require(notes[-1]['blank_lines'] == (i==7), f'Note {i+1}: unexpected blank-line status')
            cursor=y
        gap(cursor,end); add(foot,end,'footnotes_section')
        # The source contains 30 sic markers; the three already inside other strips have exact locations.
        raw_sic=list(re.finditer(r'\(sic\)',s[start:end]))
        raw_sic_count=len(raw_sic)
        require(len(raw_sic)==30 and s.count('(sic)')==30, f'pg202 raw sic count: {len(raw_sic)}/{s.count("(sic)")}')
        covered=[]
        for m in raw_sic:
            p=start+m.start(); q=p+5
            overlaps=[r['category'] for a,b,r in ledger if a<q and b>p]
            if overlaps:
                require(len(overlaps)==1 and overlaps[0] in ('synopsis','footnotes_section'),f'Unexpected covered sic at LF line {ledger.line(p)}')
                covered.append((p,overlaps[0]))
                sic_already_stripped.append(dict(lf_line=ledger.line(p),covered_by=overlaps[0],left=s[p-30:p],marker=s[p:q],right=s[q:q+30]))
                continue
            u=next((u for u in units if u['start']<=p<q<=u['end']),None)
            require(u is not None,f'sic outside unit at LF line {ledger.line(p)}')
            ctx=s[p-30:q+30]
            require(loc(ctx,u['start'],u['end'])+30==p,f'sic context at LF line {ledger.line(p)}')
            add(p,q,'sic')
            sic_contexts.append(dict(unit_id=u['unit_id'],lf_line=ledger.line(p),left=s[p-30:p],marker=s[p:q],right=s[q:q+30]))
        require(len(sic_contexts)==27 and [c for _,c in covered]==['synopsis','footnotes_section','footnotes_section'],f'sic partition: {len(sic_contexts)}, {covered}')
        expected_covered=[loc('CAPTAN(sic)',chapter_units[13][1],chapter_units[14][0])+len('CAPTAN'),loc('is(sic) own',foot,end)+2,loc('callls(sic) himself',foot,end)+6]
        require([p for p,_ in covered]==expected_covered,'Covered sic locations')
        for r in sic_contexts:
            defects.append(dict(kind='sic_marked_misprint',status='PENDING',action='Marker stripped; marked text unchanged',**r))
        # Known printed defects within excluded matter: no emendation is performed.
        for marker,lo,hi,kind in [('FREDERICK DOUGLAS.',start,pre,'title_matter'),('LLOYD S PLANTATION',chapters[3][0],chapter_units[4][0],'synopsis')]:
            p=loc(marker,lo,hi)
            defects.append(dict(kind='printed_misprint_in_excluded_matter',status='PENDING',lf_line=ledger.line(p),text=marker,action=f'Stripped with {kind}; no correction'))
    elif n == 67919:
        h1,e1=line_marker('In Louisville, KY., 1883.')
        h2,e2=line_marker('IN WASHINGTON, D. C., 1885.',e1,end)
        h3,e3=line_marker('IN WASHINGTON, D. C., 1886.',e2,end)
        add(start,h1,'title_matter')
        # The illustration is inside the single title-matter strip.
        il=loc('[Illustration: decorative bar]',start,h1)
        require(balanced(s,il,'[',']',h1)==il+len('[Illustration: decorative bar]'),'Decorative bar bracket')
        for year,a,b in [(1883,h1,e1),(1885,h2,e2),(1886,h3,e3)]:
            add(a,b,'address_heading'); record_heading(a,b,'address_heading',f'addresses-{year}')
        f1=loc('The following was delivered by FREDERICK DOUGLASS',e1,h2)
        f1_end=loc('September 24, 1883:',f1,h2)+len('September 24, 1883:')
        t1=loc('FELLOW-CITIZENS: Charged with the responsibility',f1_end,h2)
        f2=loc('On being introduced by Hon. B. K. BRUCE',e2,h3)
        f2_end=loc('spoke as follows:',f2,h3)+len('spoke as follows:')
        t2=loc('FRIENDS AND FELLOW-CITIZENS: Your committee',f2_end,h3)
        f3=loc('In introducing Mr. FREDERICK DOUGLASS',e3,end)
        f3_end=loc('made the following remarks:',f3,end)+len('made the following remarks:')
        gr=loc('LADIES AND GENTLEMEN: For many years',f3_end,end)
        gr_end=loc('will now address\nyou.',gr,end)+len('will now address\nyou.')
        f4=loc('At the conclusion of Prof. Gregory’s remarks Mr. Douglass said:',gr_end,end)
        f4_end=f4+len('At the conclusion of Prof. Gregory’s remarks Mr. Douglass said:')
        t3=loc('FRIENDS AND FELLOW-CITIZENS: I appear before you again',f4_end,end)
        for a,b in ((e1,f1),(f1_end,t1),(e2,f2),(f2_end,t2),(e3,f3),(f3_end,gr),(gr_end,f4),(f4_end,t3)):
            gap(a,b)
        for a,b in ((f1,f1_end),(f2,f2_end),(f3,f3_end),(f4,f4_end)):
            add(a,b,'framing')
        add(gr,gr_end,'other_speaker')
        sections=[]
        for heading in LOUISVILLE:
            a,b=line_marker(heading,t1,h2)
            add(a,b,'section_heading'); record_heading(a,b,'section_heading','addresses-1883')
            sections.append((a,b,heading.removesuffix('.')))
        require(sections==sorted(sections),'Louisville section order')
        unit('addresses-1883',ADDRESS_TITLES[0],t1,h2,flat(s[h1:f1_end]),sections)
        unit('addresses-1885',ADDRESS_TITLES[1],t2,h3,flat(s[h2:f2_end]))
        unit('addresses-1886',ADDRESS_TITLES[2],t3,end,flat(s[h3:f3_end]))
    elif n == 99:
        c1='Douglass, Frederick. “My Escape from Slavery.”\nThe Century Illustrated Magazine 23, n.s. 1 (Nov. 1881): 125-131.'
        c2='Douglass, Frederick. “Reconstruction.”\nAtlantic Monthly 18 (1866): 761-765.'
        a1=loc(c1); a2=loc(c2,a1+len(c1),end)
        add(start,a1,'title_matter')
        for i,(a,c,title,uid,first,b) in enumerate(((a1,c1,'My Escape from Slavery','article-1881','In the first narrative of my experience',a2),(a2,c2,'Reconstruction','article-1866','The assembling of the Second Session',end))):
            ce=a+len(c); add(a,ce,'citation_line')
            h,he=line_marker(title,ce,b); add(h,he,'article_title'); record_heading(h,he,'article_title',uid)
            t=loc(first,he,b); gap(ce,h); gap(he,t)
            unit(uid,title,t,b,flat(c))
        raw_sic_count=s.count('[sic]')
        require(raw_sic_count==1,f'pg99 [sic] count: {raw_sic_count}')
        u=units[0]; p=loc('others [sic] calkers',u['start'],u['end'])+len('others ')
        require(balanced(s,p,'[',']',u['end'])==p+5,'pg99 [sic] bracket')
        add(p,p+6,'sic')
        ctx=dict(unit_id=u['unit_id'],lf_line=ledger.line(p),left=s[p-30:p],marker='[sic] ',right=s[p+6:p+36])
        sic_contexts.append(ctx); defects.append(dict(kind='sic_marked_misprint',status='PENDING',action='Marker and following space stripped; marked text unchanged',**ctx))
    else:
        raise ValueError(f'Unexpected source {n}')

    ledger.check_overlap()
    counts=Counter(r['category'] for _,_,r in ledger)
    require(dict(counts)==EXPECTED[n],f'pg{n} ledger counts: {dict(counts)}; expected {EXPECTED[n]}')
    require(len(units)==UNIT_COUNTS[n] and len({u['unit_id'] for u in units})==len(units),f'pg{n} unit count/IDs')
    require(all(a['end']<=b['start'] for a,b in zip(units,units[1:])),f'pg{n} unit overlap/order')
    # Render the complement of the ledger within each unit, inserting generated structure only at section boundaries.
    output=[]; clean_body=[]; generated=0; unit_report=[]
    def structural(text):
        nonlocal generated
        output.append(text); generated+=nc(text)
    def render_region(a,b):
        spans=[(x,y) for x,y,_ in ledger if x<b and y>a]
        cursor=a; pieces=[]
        for x,y in spans:
            require(a<=x<y<=b and cursor<=x,f'Cross-region strip pg{n} at LF line {ledger.line(x)}')
            pieces.append(s[cursor:x]); cursor=y
        pieces.append(s[cursor:b]); retained=''.join(pieces)
        paras=paragraphs(retained)
        require(paras,f'Empty region pg{n} at LF line {ledger.line(a)}')
        rendered='\n\n'.join(paras)
        require(''.join(c for c in retained if not c.isspace())==''.join(c for c in rendered if not c.isspace()),'Retained character sequence changed')
        output.extend(paras); clean_body.extend(paras)
    for u in units:
        a,b=u['start'],u['end']; uid=u['unit_id']; structural(f'[[unit {uid} | {u["label"]}]]')
        cursor=a
        for x,y,title in u['sections']:
            render_region(cursor,x); structural(f'[[section {title}]]'); cursor=y
        render_region(cursor,b)
        unit_report.append(dict(unit_id=uid,label=u['label'],lf_line_range=[ledger.line(a),ledger.line(b-1)],sections=[t for _,_,t in u['sections']],date_basis=basis[uid]))
    clean='\n\n'.join(output)+'\n'
    body='\n\n'.join(clean_body)
    raw_chars=nc(s[start:end]); stripped_chars=sum(r['non_whitespace_chars'] for _,_,r in ledger); body_chars=nc(body)
    difference=raw_chars-stripped_chars-body_chars
    require(difference==0,f'pg{n} conservation: {raw_chars} - {stripped_chars} - {body_chars} = {difference}')
    # Independent whole-envelope complement check: no character may be lost, duplicated or reordered.
    cursor=start; retained=[]
    for a,b,_ in ledger:
        retained.append(s[cursor:a]); cursor=b
    retained.append(s[cursor:end])
    require(''.join(c for c in ''.join(retained) if not c.isspace())==''.join(c for c in body if not c.isspace()),f'pg{n} whole-envelope retained character sequence changed')
    require(nc(clean)==generated+body_chars,f'pg{n} structural count mismatch')
    bad=contamination(clean,CONTAMINATION)
    for p in clean_body:
        if len(p.split())>=4 and p.isupper(): bad.append(f'uppercase paragraph: {p}')
    if n==202:
        for _,_,context in NOTE_MARKERS:
            if context in body: bad.append(f'note marker: {context}')
    require(not bad,f'pg{n} contamination: {bad!r}')
    report=dict(source_sha256=SOURCES[n][1],units=unit_report,stripped_spans=[r for _,_,r in ledger],ledger_counts=dict(counts),expected_ledger_counts=EXPECTED[n],headings=sorted(headings,key=lambda r:r['lf_line_range']),synopses=synopses,footnotes=dict(count=len(notes),numbers=[r['number'] for r in notes],sequence_valid=True,bodies=notes,markers=note_marker_records),raw_sic_count=raw_sic_count,sic_contexts=sic_contexts,sic_already_stripped=sic_already_stripped,source_defects=defects,conservation=dict(source_non_whitespace_chars=raw_chars,clean_non_whitespace_chars=body_chars,stripped_non_whitespace_chars=stripped_chars,difference=difference,structural_non_whitespace_chars=generated),retained_character_sequence_passed=True,contamination=dict(passed=True,matches=bad),clean_sha256=hashlib.sha256(clean.encode('utf-8')).hexdigest())
    return clean,report


def main():
    results={}
    for n,(name,pin,size) in SOURCES.items():
        path=BASE/f'data/raw/pg{n}.txt'
        s=load_pinned(path,pin,'corpora/frederick_douglass/fetch.sh')
        require(path.stat().st_size==size,f'pg{n} byte count mismatch')
        results[name]=strip_source(n,s)
    require(sum(len(r['units']) for _,r in results.values())==39,'Total unit count')
    dest=BASE/'data/clean'; dest.mkdir(parents=True,exist_ok=True)
    report={}
    for name,(clean,r) in results.items():
        (dest/f'{name}.txt').write_bytes(clean.encode('utf-8')); report[name]=r
        print(f'{name}: raw SHA-256 {r["source_sha256"]}; conservation {r["conservation"]}; units {len(r["units"])}; footnotes {r["footnotes"]["count"]}; stripped spans {len(r["stripped_spans"])}')
    (BASE/'data/strip_report.json').write_bytes((json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(f'Total units: {sum(len(r["units"]) for r in report.values())}; structural non-whitespace characters: {sum(r["conservation"]["structural_non_whitespace_chars"] for r in report.values())}')


if __name__=='__main__':
    main()
