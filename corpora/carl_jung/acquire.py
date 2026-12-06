"""Build Jung's 49 dated source units from three byte-pinned Gutenberg texts.

Only the Python standard library and the checked-in corpus_kit are used.
Run from the repository root: python corpora/carl_jung/acquire.py
No fetching, model calls, source emendation or chunking occurs here.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from corpus_kit.source import envelope, load_pinned
from corpus_kit.spans import Ledger, balanced, contamination, nc, unique

BASE = Path(__file__).resolve().parent
SOURCES = {
    48225: 'ab21ad83f972ee93a3a62ee34927259d102200839159aa99b665be41d90bfc17',
    65903: '07b808b69c98854f3a5e8745439d889cf1e8c01b7b4f957511c6a3d18152e498',
    66041: '1a23be386f70f7815466383d6126dfaa1e91a5f920be7946d2642e2d584d4d87',
}
ROMANS = 'I II III IV V VI VII VIII IX X XI XII XIII XIV XV'.split()
TABLE_LINES = {
    'I': [(2382,2386),(2388,2391)],
    'II': [(4730,4766),(4771,4832),(4916,4948),(5172,5173),
           (5186,5192),(5203,5209),(5256,5262),(5280,5289),
           (5291,5300),(5571,5594),(5618,5619),(5624,5627),
           (5636,5637),(5699,5717)],
    'V': [(8155,8162),(8169,8180),(8248,8253),(8272,8281),
          (8295,8295),(8309,8309)],
}
DATES_CP = {
    1:('1902','year'),2:('1909-09','month'),3:('1909','year'),4:('1911','year'),
    5:('1911','year'),6:('1912','year'),7:('1913-08-05','day'),
    8:('1913','year'),10:('1914','year'),11:('1913','year'),
    12:('1914','year'),14:('1917','year'),15:('1916','year'),
}
LETTERS = [('I','loy',None),('II','jung','1913-01-28'),('III','loy',None),
           ('IV','jung','1913-02-04'),('V','loy',None),('VI','jung','1913-02-11'),
           ('VII','loy',None),('VIII','jung','1913-02-18'),('IX','loy',None),
           ('X','jung','1913-03')]
TABLE_ANCHORS = [('I',
  2382,
  2386,
  ('ages were written; these were later found by chance.\n'
   'One such, written in red ink, was as follows:\n'
   '\n'
   '    -------------------               ------------------\n'
   '    | Conventi        |               |  Co',
   100),
  ('Ivenes. |               |     vent.      |\n'
   '    -------------------               ------------------\n'
   '\n'
   '                -------------------------------\n'
   '                |    Gen palus, vent allis    |\n'
   '   ',
   100)),
 ('I',
  2388,
  2391,
  ('venes. |               |     vent.      |\n'
   '    -------------------               ------------------\n'
   '\n'
   '                -------------------------------\n'
   '                |    Gen palus, vent allis    |\n'
   '    ',
   100),
  ('  |\n'
   '                | ton prost afta ben genallis.|\n'
   '                -------------------------------\n'
   '\n'
   'Unfortunately, I never obtained any interpretation of this. S. W.\n'
   'was quite inaccessible in this ma',
   100)),
 ('II',
  4730,
  4766,
  ('rary to expectation, the behaviour is\n'
   'quite otherwise.\n'
   '\n'
   '\n'
   'I.--AN EXAMPLE OF A NORMAL REACTION TYPE.\n'
   '\n'
   '    --------+----------------+--------------------------+----------------\n'
   '            |   Reaction  ',
   100),
  ('    need                |\n'
   '    --------+----------------+--------------------------+----------------\n'
   '\n'
   '\n'
   'II.--AN EXAMPLE OF AN HYSTERICAL REACTION TYPE.\n'
   '\n'
   '    --------+----------------+-------------------',
   100)),
 ('II',
  4771,
  4832,
  ('----+--------------------------+----------------\n'
   '\n'
   '\n'
   'II.--AN EXAMPLE OF AN HYSTERICAL REACTION TYPE.\n'
   '\n'
   '    --------+----------------+--------------------------+----------------\n'
   '            |   Reaction  ',
   100),
  ('union                   |\n'
   '    --------+----------------+--------------------------+----------------\n'
   '\n'
   'The following diagrams illustrate the reaction times in an association\n'
   'experiment in four normal te',
   100)),
 ('II',
  4916,
  4948,
  ('e whole reaction. The following\n'
   'example shows a case of hysteria with many failures of reaction:--\n'
   '\n'
   '    ----------------------------------------------------------------------\n'
   '      Stimulus     | Reac',
   100),
  ('gs or flies       |     +\n'
   '    ---------------------------------------------------------------------\n'
   '\n'
   'In example II. we find a characteristic phenomenon. The test-person\n'
   'is not content with the require',
   100)),
 ('II',
  5172,
  5173,
  ('the middle (8) is the probable average of this series.\n'
   '\n'
   'The probable averages of the reaction are:\n'
   '\n'
   '     A     B     C\n'
   '    10·0  12·0  13·5.\n'
   '\n'
   'No conclusions can be drawn from this result. But the aver',
   100),
  (' this series.\n'
   '\n'
   'The probable averages of the reaction are:\n'
   '\n'
   '     A     B     C\n'
   '    10·0  12·0  13·5.\n'
   '\n'
   'No conclusions can be drawn from this result. But the average\n'
   'reaction times calculated separately ',
   100)),
 ('II',
  5186,
  5192,
  ('periment, the longest time for the critical reactions.\n'
   '\n'
   'THE PROBABLE AVERAGE OF THE REACTION TIME.\n'
   '\n'
   '    ---------------------------------------------\n'
   '             for            |  A   |  B   |  C\n'
   '   ',
   100),
  ('\n'
   '    Post-critical reactions | 10·0 | 11·0 | 13·0\n'
   '    ---------------------------------------------\n'
   '\n'
   'The difference between the reaction times, let us say between the\n'
   'indifferent and the critical, is ',
   100)),
 ('II',
  5203,
  5209,
  ('for the indifferent, critical, etc., reactions.\n'
   '\n'
   'THE AVERAGE COMPLEX-INDICATORS FOR EACH REACTION.\n'
   '\n'
   '    ---------------------------------------------\n'
   '             for            |  A   |  B   |  C\n'
   '   ',
   100),
  ('2\n'
   '    Post-critical reactions |  0·6 |  1·0 | 0·8\n'
   '    ---------------------------------------------\n'
   '\n'
   'The difference between the indifferent and critical reactions for A =\n'
   '0·7, for B = 0, for C = 0·4. ',
   100)),
 ('II',
  5256,
  5262,
  (' of the table. In this respect, too, A\n'
   'occupies first place.\n'
   '\n'
   'IMPERFECT REPRODUCTIONS WHICH OCCUR.\n'
   '\n'
   '    ----------------------------------------\n'
   '              in            |  A |  B |  C\n'
   '    --------',
   100),
  ('9 |  9 | 12\n'
   '    Post-critical reactions |  5 |  7 |  7\n'
   '    ----------------------------------------\n'
   '\n'
   'Naturally, here, too, there is a probability that the greater the\n'
   'number of the imperfect reproduct',
   100)),
 ('II',
  5280,
  5289,
  (' number\n'
   'expected, for C they are 0·9 higher, while for B they are lower.\n'
   '\n'
   'IMPERFECT REPRODUCTIONS.\n'
   '\n'
   '    ----------------------------------------------\n'
   '           Which may be expected                 ',
   100),
  ('   C |      9·9    |    11·1   |      9·0      |\n'
   '    ----------------------------------------------\n'
   '\n'
   '       -------------------------------------------\n'
   '       |           Which really occur\n'
   '       ---',
   100)),
 ('II',
  5291,
  5300,
  ('  C |      9·9    |    11·1   |      9·0      |\n'
   '    ----------------------------------------------\n'
   '\n'
   '       -------------------------------------------\n'
   '       |           Which really occur\n'
   '       ----',
   100),
  ('    7\n'
   '     C |    11       |    12      |      7\n'
   '       -------------------------------------------\n'
   '\n'
   'All this points to the fact that in the subject A the critical stimulus\n'
   'words acted with the greate',
   100)),
 ('II',
  5571,
  5594,
  ('e\n'
   'formed according to logical-linguistic standards, and the associations\n'
   'were arranged as follows:\n'
   '\n'
   '                                          Husband    Wife    Difference\n'
   '\n'
   '      I. Co-ordination     ',
   100),
  ('                     Average difference  ----- = 11·5\n'
   '                                           15\n'
   '\n'
   'As can be seen from this example, I utilise the difference to\n'
   'demonstrate the degree of the analogy',
   100)),
 ('II',
  5618,
  5619,
  (' cent.\n'
   'From these numbers we see that relatives show a tendency to agreement in\n'
   'the reaction type.\n'
   '\n'
   '    III. Difference between fathers and children = 4·2.\n'
   '             "         "    mothers  "     "',
   100),
  ('ference between fathers and children = 4·2.\n'
   '             "         "    mothers  "     "     = 3·5.\n'
   '\n'
   'The reaction types of children come nearer to the type of the mother\n'
   'than to the father.\n'
   '\n'
   '    IV. D',
   100)),
 ('II',
  5624,
  5627,
  ('  = 3·5.\n'
   '\n'
   'The reaction types of children come nearer to the type of the mother\n'
   'than to the father.\n'
   '\n'
   '    IV. Difference between fathers and their sons       = 3·1.\n'
   '            "         "       "     "',
   100),
  (' mothers  "    "   sons       = 4·7.\n'
   '            "         "       "     "    "   daughters  = 3·0.\n'
   '\n'
   '[Illustration: FIG. 11.\n'
   '\n'
   'Tracing A. ---- father; ..... mother; ++++ daughter.\n'
   '\n'
   'I. Assoc. by co-ordi',
   100)),
 ('II',
  5636,
  5637,
  ('I. Assoc. by co-ordination; II. sub and supraordination; III. contrast,\n'
   'etc. (see previous page).]\n'
   '\n'
   '    V. Difference between brothers = 4·7.\n'
   '           "         "    sisters  = 5·1.\n'
   '\n'
   'If the married ',
   100),
  ('evious page).]\n'
   '\n'
   '    V. Difference between brothers = 4·7.\n'
   '           "         "    sisters  = 5·1.\n'
   '\n'
   'If the married sisters are omitted from the comparison we get the\n'
   'following result:\n'
   '\n'
   'Difference of ',
   100)),
 ('II',
  5699,
  5717,
  ('ions is often very extraordinary. I will\n'
   'reproduce here the associations of a mother and daughter.\n'
   '\n'
   '     Stimulus Word.       Mother.            Daughter.\n'
   '\n'
   '    to pay attention   diligent pupil      p',
   100),
  ('k\n'
   '    fruit              sweet               sweet\n'
   '    merry              happy child         child\n'
   '\n'
   'One might indeed think that in this experiment, where full scope is\n'
   'given to chance, individuality ',
   100)),
 ('V',
  8155,
  8162,
  ('\n'
   'are on the same day.)\n'
   '\n'
   'In this way the patient arrived at the following series of\n'
   'associations:--\n'
   '\n'
   '    He is born on                          26 II.\n'
   '    His mistress                           28 VIII',
   100),
  ('The patient is born                    II. 75.\n'
   '    His mistress                           VIII. 85.\n'
   '\n'
   'He is now 36 years old, his mistress 25.\n'
   '\n'
   'If this series of associations is written in the usual fi',
   100)),
 ('V',
  8169,
  8180,
  ('is series of associations is written in the usual figures, the\n'
   'following addition is arrived at:--\n'
   '\n'
   '    26. II.     =     262\n'
   '    28. VIII.   =     288\n'
   '     1. III.    =      13\n'
   '    26. II.     =     ',
   100),
  ('      25    =      25\n'
   '          36    =      36\n'
   '                     ----\n'
   '                     2477\n'
   '\n'
   'This series, which includes all the members of his family, gives the\n'
   'number 2477.\n'
   '\n'
   'This constructio',
   100)),
 ('V',
  8248,
  8253,
  ('mber contains\n'
   'twenty-six days. His next thought is to add this and the other figures\n'
   'of the dream:\n'
   '\n'
   '     26\n'
   '    315\n'
   '      1\n'
   '    ___\n'
   '    342\n'
   '    ___\n'
   '\n'
   'With 342 he carries out the same operation as on 31',
   100),
  ('is to add this and the other figures\n'
   'of the dream:\n'
   '\n'
   '     26\n'
   '    315\n'
   '      1\n'
   '    ___\n'
   '    342\n'
   '    ___\n'
   '\n'
   'With 342 he carries out the same operation as on 315, splitting it into\n'
   '3--4--2. Whereas before it ',
   100)),
 ('V',
  8272,
  8281,
  ('and the\n'
   'other in the 7th. Adding these figures together we get the determination\n'
   'of the number 26.\n'
   '\n'
   '                          Child of 7 months\n'
   '                            "    " 7   "\n'
   '               ',
   100),
  ('                  __\n'
   '                                  26   "\n'
   '                                  __\n'
   '\n'
   'It seems as if the number twenty-six were determined by the number of\n'
   'the lost times of pregnancy. T',
   100)),
 ('V',
  8295,
  8295,
  ('is play with figures, by adding to the figure 26\n'
   'the two complete pregnancies of nine months each.\n'
   '\n'
   '    26 + 9 + 9 = 44\n'
   '\n'
   'If we follow the tendency to split up the numbers we get 2 + 6 and 4 +\n'
   '4, two g',
   100),
  (', by adding to the figure 26\n'
   'the two complete pregnancies of nine months each.\n'
   '\n'
   '    26 + 9 + 9 = 44\n'
   '\n'
   'If we follow the tendency to split up the numbers we get 2 + 6 and 4 +\n'
   '4, two groups of figures whi',
   100)),
 ('V',
  8309,
  8309,
  ('. An ingenious fancy playing round will\n'
   'discover the following difference between the two numbers:\n'
   '\n'
   '    3 × 1 × 5 = 15.      3 × 4 × 2 = 24.      24 - 15 = 9\n'
   '\n'
   'Here again we come upon the important fig',
   100),
  ('wing difference between the two numbers:\n'
   '\n'
   '    3 × 1 × 5 = 15.      3 × 4 × 2 = 24.      24 - 15 = 9\n'
   '\n'
   'Here again we come upon the important figure 9, which neatly combines\n'
   'the reckoning of the pregnanc',
   100))]


def require(ok, message):
    if not ok: raise ValueError(message)


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def json_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


class Selection:
    def __init__(self, source, number):
        self.s = source
        self.number = number
        self.ledger = Ledger(source)
        self.lines = source.splitlines(keepends=True)
        self.starts = [0]
        for line in self.lines: self.starts.append(self.starts[-1] + len(line))
        self.keeps = []
        self.units = []
        self.pending = []
        self.arithmetic_hits = []
        self.contamination_hits = {}
        self.headings = []
        self.tables = []
        self.note_reconciliation = {}

    def lf(self, lineno):
        require(1 <= lineno <= len(self.lines) + 1, f'Invalid LF line {lineno}')
        return self.starts[lineno - 1]

    def marker(self, line, full=False):
        """An exact, unique (possibly extended) source anchor at a specified LF line."""
        a = self.lf(line)
        require(1 <= line <= len(self.lines), 'Invalid anchor line')
        value = self.lines[line - 1].rstrip('\n')
        require(bool(value), f'Empty anchor at pg{self.number}, LF {line}')
        if full:
            anchor = value + '\n'
            require(unique(self.s, anchor) == a, f'Nonunique anchor LF {line}')
            return a
        left, right = a, a + len(value)
        while True:
            anchor = self.s[left:right]
            if self.s.find(anchor) == left and self.s.find(anchor, left + 1) == -1:
                require(unique(self.s, anchor) == left, 'Exact-marker mismatch')
                return a
            require(left > 0 or right < len(self.s), f'Cannot anchor LF {line}')
            left = max(0, left - 60)
            right = min(len(self.s), right + 60)

    def find_line(self, text, lo=1, hi=None):
        end = len(self.lines) + 1 if hi is None else hi
        matches = [i for i in range(lo, end) if self.lines[i-1].strip() == text]
        require(len(matches) == 1, f'pg{self.number} line text not unique in region: {text!r}, {matches}')
        self.marker(matches[0]); return matches[0]

    def add(self, a, b, category, **extra):
        if a == b: return
        require(a < b, f'Reversed {category}')
        # Every strip is identified by at least one unique exact-text anchor.
        text = self.s[a:b]
        if text.strip():
            left, right = a, min(b, a + 72)
            while True:
                context = self.s[left:right]
                if self.s.find(context) == left and self.s.find(context, left + 1) == -1:
                    require(unique(self.s, context) == left, f'Nonunique {category} strip marker')
                    break
                require(left > 0 or right < len(self.s), f'Nonunique {category}')
                left = max(0,left - 80); right = min(len(self.s),right + 80)
        self.ledger.add(a,b,category)
        rec = self.ledger.entries[-1][2]
        rec.update({'source':f'pg{self.number}.txt','sha256':sha(text),'exact_anchor_sha256':sha(self.s[left:right]) if text.strip() else sha(text)})
        rec.update(extra)

    def add_except_numeric_markers(self,a,b,category,**extra):
        cursor=a
        for m in re.finditer(r'\[\d+\]',self.s[a:b]):
            x=a+m.start();y=a+m.end()
            if cursor<x:self.add(cursor,x,category,**extra)
            cursor=y
        if cursor<b:self.add(cursor,b,category,**extra)

    def add_lines(self, first, last, category, **extra):
        self.marker(first); self.marker(last)
        a=self.lf(first);b=self.lf(last+1)
        self.add(a,b,category,**extra)

    def unit(self, uid, label, first, last_exclusive, date, precision, locator, work, date_source):
        require(first < last_exclusive, f'Empty unit {uid}')
        self.marker(first)
        a=self.lf(first); b=self.lf(last_exclusive)
        require(not any(a < y and x < b for x,y in self.keeps), f'Overlapping unit {uid}')
        self.keeps.append((a,b))
        self.units.append(dict(unit_id=uid,label=label,date=date,date_precision=precision,
                               date_source=date_source,locator=locator,work=work,source=self.number,
                               raw_lf_range=[first,last_exclusive-1],_start=a,_end=b))

    def strip_illustrations(self):
        for m in re.finditer(r'\[Illustration(?=[:\]])',self.s):
            close=balanced(self.s,m.start(),'[',']',len(self.s))
            # Skip material already excluded (front matter or a note/table), otherwise remove caption.
            if any(a <= m.start() and close <= b for a,b,_ in self.ledger.entries):continue
            if not any(a <= m.start() and close <= b for a,b in self.keeps):continue
            self.add(m.start(),close,'illustration')

    def strip_standalone(self,pattern,category):
        for m in re.finditer(pattern,self.s):
            if not any(a <= m.start() and m.end() <= b for a,b in self.keeps):continue
            if any(a <= m.start() and m.end() <= b for a,b,_ in self.ledger.entries):continue
            self.add(m.start(),m.end(),category)

    def complement(self, category_fn):
        """Categorise all outside-unit characters without overwriting internal strips."""
        sections=sorted(self.keeps)
        last=0
        for a,b in sections:
            if last < a:
                for x,y,cat in category_fn(last,a): self._outside_add(x,y,cat)
            last=b
        if last < len(self.s):
            for x,y,cat in category_fn(last,len(self.s)):self._outside_add(x,y,cat)

    def _outside_add(self,a,b,category):
        conflicts=sorted((x,y) for x,y,_ in self.ledger.entries if x < b and y > a)
        cursor=a
        for x,y in conflicts:
            if cursor<x:self.add(cursor,min(x,b),category)
            cursor=max(cursor,y)
        if cursor<b:self.add(cursor,b,category)

    def finish(self):
        self.ledger.check_overlap()
        ordered = list(self.ledger)
        for u in self.units:
            a=u.pop('_start'); b=u.pop('_end')
            out=[]; pos=a
            for x,y,rec in ordered:
                if y <= a:continue
                if x >= b:break
                require(x >= pos and y <= b, f'Partial strip crosses unit: {u["unit_id"]}, {rec["category"]}')
                out.append(self.s[pos:x]);pos=y
            out.append(self.s[pos:b]);raw=''.join(out)
            clean=raw.strip('\n')
            require(bool(clean.strip()),f'Empty clean {u["unit_id"]}')
            require(not re.search(r'(?m)^\s*Footnote\s+\d+:',clean),f'Note survives {u["unit_id"]}')
            u['word_count']=len(clean.split());u['clean_sha256']=sha(clean+'\n')
            u['clean_text']=clean
        # Source character conservation includes whitespace and markup; not a lossy normalisation.
        stripped=sum(nc(self.s[x:y]) for x,y,_ in ordered)
        kept=nc(self.s)-stripped
        require(nc(self.s)==kept+stripped, 'Conservation failure')
        actual_kept=sum(nc(u['clean_text']) for u in self.units)
        require(actual_kept==kept, f'Conservation, kept source versus rendered units: pg{self.number} {actual_kept}!={kept}')
        marker_categories=Counter()
        for m in re.finditer(r'\[(\d+)\]',self.s):
            enclosing=[r['category'] for a,b,r in ordered if a<=m.start() and m.end()<=b]
            require(len(enclosing)==1,f'Unaccounted marker pg{self.number} LF {self.ledger.line(m.start())}')
            marker_categories[enclosing[0]]+=1
        self.note_reconciliation.update(marker_total=sum(marker_categories.values()),marker_categories=dict(sorted(marker_categories.items())),note_body_spans=sum(r['category']=='note_body' for a,b,r in ordered))
        return dict(original=nc(self.s),kept=actual_kept,stripped=stripped,difference=nc(self.s)-actual_kept-stripped)


def categorise(a,b,boundaries):
    require(boundaries==sorted(boundaries),'Unordered category boundaries')
    cuts=sorted({a,b,*[p for p,_ in boundaries if a<p<b]})
    return [(x,y,next(cat for p,cat in reversed(boundaries) if p<=x))
            for x,y in zip(cuts,cuts[1:])]


def inspect_tables(sel):
    for chapter, first, last, left, right in TABLE_ANCHORS:
        a=unique(sel.s,left[0])+left[1]
        b=unique(sel.s,right[0])+right[1]
        require([sel.ledger.line(a),sel.ledger.line(b-1)]==[first,last],
                f'Table marker/range mismatch: {chapter} {first}-{last}')
        snippet=sel.s[a:b]
        require(snippet.strip(),f'Empty table at {first}')
        sel.add(a,b,'table',chapter=chapter,table_lf=[first,last])
        sel.tables.append(dict(source='pg48225.txt',chapter=chapter,lf_range=[first,last],
                               category='table',non_whitespace_chars=nc(snippet),sha256=sha(snippet)))


def chapter_headings(sel, lo, hi):
    pattern=re.compile(r'(?m)^CHAPTER ([IVX]+)\n')
    result=[]
    for m in pattern.finditer(sel.s,lo,hi):
        chapter=m.group(1)
        require(chapter in ROMANS, f'Invalid chapter heading {chapter}')
        line=sel.ledger.line(m.start());sel.marker(line)
        # Title may wrap; all contiguous nonblank heading lines are included.
        p=m.end();tail=sel.s[p:hi]
        candidate=re.match(r'\n((?:[^\n]+\n)+)',tail)
        require(candidate, f'Missing title Ch. {chapter}')
        title_lines=candidate.group(1).strip().splitlines()
        title=re.sub(r'\[\d+\]','', ' '.join(x.strip() for x in title_lines))
        t_end=p+candidate.end()
        result.append((chapter,m.start(),t_end,title,line))
    require([r[0] for r in result]==ROMANS, f'CP heading sequence: {[r[0] for r in result]}')
    return result


def cp(sel):
    s=sel.s
    cp_work='Collected Papers on Analytical Psychology'
    titles=[('cp-preface-2','Author’s Preface to Second Edition', '1917-06','month',165,305),
            ('cp-preface-1','Author’s Preface to First Edition','1916-01','month',305,449)]
    for uid,title,date,precision,a,b in titles:
        a=sel.find_line("AUTHOR'S PREFACE TO "+('SECOND' if uid.endswith('2') else 'FIRST')+' EDITION'); b=sel.find_line("AUTHOR'S PREFACE TO FIRST EDITION") if uid.endswith('2') else sel.find_line('CONTENTS')
        sel.unit(uid,title,a,b,date,precision,f'Collected Papers (1917), {title}',cp_work,'edition preface date')
    start=sel.find_line('CHAPTER I',1100,1400)
    end=sel.find_line('INDEX',18000,19600)
    chapters=chapter_headings(sel,sel.lf(start),sel.lf(end))
    ends=[r[1] for r in chapters[1:]]+[sel.lf(end)]
    foreword=unique(s,'\nFOREWORD TO CHAPTER XIV\n')+1
    require(sel.ledger.line(foreword)==13669,'Foreword boundary')
    signature='    C. G. JUNG.\n\n    KÜSNACHT-ZÜRICH,\n    _March, 1917_.\n'
    foreword_end=unique(s,signature,foreword,chapters[13][1])+len(signature)
    require(sel.ledger.line(foreword_end-1)==13723,'Foreword signature boundary')
    ends[12]=foreword
    for (chapter,head,title_end,title,head_line),stop in zip(chapters,ends):
        sel.headings.append(dict(source=48225,chapter=chapter,title=title,lf_line=head_line))
        # Chapter and title are editorial locators, not Jung's argument.
        sel.add_except_numeric_markers(head,title_end,'heading',chapter=chapter)
        cnum=ROMANS.index(chapter)+1
        body_first=sel.ledger.line(title_end)+1
        body_end=sel.ledger.line(stop)
        if cnum == 9:
            corr=sel.find_line('CORRESPONDENCE BETWEEN DR. JUNG AND DR. LOY APPEARING IN',body_first,body_end)
            corr_a=sel.lf(corr)
            letter_re=re.compile(r'(?m)^([IVX]+)\.?\n\n_From Dr\. (Loÿ|Jung)\._\n')
            matches=list(letter_re.finditer(s,title_end,stop))
            require([(m.group(1),m.group(2).lower().replace('ÿ','y')) for m in matches]==[(x,y) for x,y,_ in LETTERS],f'Letter headings changed: {[(x.group(1),x.group(2)) for x in matches]}')
            sel.add(corr_a,matches[0].start(),'correspondence_heading',chapter='IX')
            for i,(m,(roman,who,date)) in enumerate(zip(matches,LETTERS)):
                nxt=matches[i+1].start() if i+1<len(matches) else stop
                if who=='loy':sel.add(m.start(),nxt,'letter_loy',chapter='IX',roman=roman)
                else:
                    sel.add(m.start(),m.end(),'correspondence_heading',chapter='IX',roman=roman)
                    tail=s[m.end():nxt]
                    dateline=re.match(r'(?:\s*\n)?[ \t]*[^\n]*1913\.[ \t]*\n',tail)
                    require(dateline is not None,f'Jung letter {roman}: missing date line')
                    sel.add(m.end(),m.end()+dateline.end(),'letter_dateline',chapter='IX',roman=roman)
                    a=m.end()+dateline.end()
                    # Unit keeps exact letter prose, not the source roman/header/date.
                    uid='cp-09-'+roman.lower()
                    sel.keeps.append((a,nxt))
                    sel.units.append(dict(unit_id=uid,label=f'Letter {roman} to Dr. Loÿ',date=date,
                                          date_precision='month' if len(date)==7 else 'day',
                                          date_source='letter dateline',locator=f'Collected Papers (1917), Ch. IX — letter to Dr. Loÿ, {date}',
                                          work=cp_work,source=48225,raw_lf_range=[sel.ledger.line(a),sel.ledger.line(nxt)],_start=a,_end=nxt))
            continue
        if cnum==13:
            p2=unique(s,'PART II.[201]',title_end,stop)
            part1=sel.find_line('PART I',body_first,body_end)
            part2=sel.ledger.line(p2)
            p1=unique(s,'\nPART I\n',title_end,stop)+1
            require(sel.ledger.line(p1)==part1==12352,'Part I boundary')
            sel.add(p1,sel.lf(part1+1),'part_heading',chapter='XIII')
            sel.add_except_numeric_markers(p2,sel.lf(part2+1),'part_heading',chapter='XIII')
            for code,a,b,date,label,provenance,locator in [
                ('cp-13-intro',title_end,p1,'1914','Chapter XIII, Introduction',
                 'chapter-title footnote: Part I is the unaltered 1908 text; the introduction precedes it',
                 'Collected Papers (1917), Ch. XIII — THE CONTENT OF THE PSYCHOSES, Introduction'),
                ('cp-13-1',sel.lf(part1+1),p2,'1908','Chapter XIII, Part I','chapter-title footnote',
                 f'Collected Papers (1917), Ch. XIII — {title}, Part I'),
                ('cp-13-2',sel.lf(part2+1),stop,'1914','Chapter XIII, Part II','chapter-title footnote',
                 f'Collected Papers (1917), Ch. XIII — {title}, Part II')]:
                sel.keeps.append((a,b))
                sel.units.append(dict(unit_id=code,label=label,date=date,date_precision='year',
                                      date_source=provenance,locator=locator,work=cp_work,source=48225,
                                      raw_lf_range=[sel.ledger.line(a),sel.ledger.line(b-1)],_start=a,_end=b))
            continue
        if cnum==14:
            foreword_heading='FOREWORD TO CHAPTER XIV\n'
            sel.add(foreword,foreword+len(foreword_heading),'heading',chapter='XIV')
            sel.keeps.append((foreword,foreword_end))
            sel.units.append(dict(unit_id='cp-14-foreword',label='Chapter XIV, Foreword',date='1917-03',
                                  date_precision='month',date_source='foreword signature',
                                  locator='Collected Papers (1917), Ch. XIV — Foreword',work=cp_work,source=48225,
                                  raw_lf_range=[sel.ledger.line(foreword),sel.ledger.line(foreword_end-1)],_start=foreword,_end=foreword_end))
            apparatus_heading=unique(s,'\nFOOTNOTES:\n\n[Footnote 194:',foreword_end,head)+1
            sel.add(apparatus_heading,apparatus_heading+len('FOOTNOTES:'),'note_heading',chapter='XIII')
        date,precision=DATES_CP[cnum]
        a=head if cnum==14 else title_end
        sel.keeps.append((a,stop))
        sel.units.append(dict(unit_id=f'cp-{cnum:02d}',label=title,date=date,date_precision=precision,
                              date_source='chapter-title footnote',locator=f'Collected Papers (1917), Ch. {chapter} — {title}',
                              work=cp_work,source=48225,raw_lf_range=[sel.ledger.line(a),sel.ledger.line(stop)],_start=a,_end=stop))
    notes=list(re.finditer(r'\[Footnote (\d+):',s))
    require(len(notes)==257,'CP note count')
    require([int(m[1]) for m in notes]==list(range(1,258)),'CP note sequence')
    for m in notes:
        close=balanced(s,m.start(),'[',']',len(s))
        sel.add(m.start(),close,'note_body',note=int(m[1]))
    # A note-marker is a literal bracketed number, not a free-standing bracketed quote.
    markers=list(re.finditer(r'\[(\d+)\]',s))
    require(len(markers)==257,'CP marker count')
    require([int(m[1]) for m in markers]==list(range(1,258)),'CP note marker bijection')
    sel.note_reconciliation.update(note_labels=257, marker_bijection=True)
    sel.strip_standalone(r"(?m)^AUTHOR'S PREFACE TO (?:FIRST|SECOND) EDITION$",'heading')
    inspect_tables(sel)
    bibliography_start=unique(s,'\nLITERATURE.\n\n     1. FREUD.')+1
    bibliography_end=unique(s,'\nFOOTNOTES:\n\n[Footnote 125:')+1
    require([sel.ledger.line(bibliography_start),sel.ledger.line(bibliography_end-1)]==[6764,6810], 'Bibliography boundaries')
    bibliography=s[bibliography_start:bibliography_end]
    bibliography_labels=[int(m) for m in re.findall(r'(?m)^     (\d+)\. ',bibliography)]
    require(bibliography_labels==list(range(1,15)), f'Bibliography entry sequence: {bibliography_labels}')
    sel.add(bibliography_start,bibliography_end,'bibliography',chapter='II',entry_labels=bibliography_labels)
    sel.strip_illustrations()
    sel.strip_standalone(r'(?m)^FOOTNOTES:[ \t]*$', 'note_heading')
    for m in markers:
        if not any(a<=m.start() and m.end()<=b for a,b,r in sel.ledger.entries):
            sel.add(m.start(),m.end(),'note_marker',note=int(m[1]))
    # All remaining unselected material is accurately categorised using exact boundaries.
    env_start,env_end=envelope(s)
    front=unique(s,"\nAUTHOR'S PREFACE TO SECOND EDITION\n")+1
    editor=unique(s,"\nEDITOR'S PREFACE TO SECOND EDITION\n")+1
    contents=unique(s,'\nCONTENTS\n')+1
    body=sel.lf(start)
    transcriber=unique(s,'  +----------------------------------------------------------------------+\n  |                                                                      |\n  |                     Transcriber notes:')
    boundaries=[(0,'gutenberg_header'),(env_start,'front_matter'),(editor,'editor_preface'),
                (front,'heading'),(contents,'contents'),(body,'heading'),(sel.lf(end),'index'),
                (transcriber,'transcriber'),(env_end,'gutenberg_footer')]
    sel.complement(lambda a,b: categorise(a,b,boundaries))


def pu(sel):
    s=sel.s; work='Psychology of the Unconscious'
    note_line=sel.find_line('AUTHOR’S NOTE',1190,1220)
    cont_line=sel.find_line('CONTENTS',1230,1250)
    part1=sel.find_line('PART I',1590,1640)
    intro=sel.find_line('INTRODUCTION',part1+1,1700)
    part2=sel.find_line('PART II',5000,5100)
    notes=sel.find_line('NOTES',14870,14940)
    index=sel.find_line('INDEX',21480,21510)
    # Author's note is independent of the contents that follow it.
    sel.keeps.append((sel.lf(note_line+1),sel.lf(cont_line)))
    sel.units.append(dict(unit_id='pu-note',label='Author’s Note',date='1912',date_precision='year',
                          date_source='external German book edition',locator='Psychology of the Unconscious (1916), Author’s Note',
                          work=work,source=65903,raw_lf_range=[note_line+1,cont_line-1],_start=sel.lf(note_line+1),_end=sel.lf(cont_line)))
    epigraph=unique(s,'“_Therefore theory, which gives to facts their value and significance,\n')
    ferrero_end=unique(s,FERRERO_CITATION)+len(FERRERO_CITATION)
    require(sel.ledger.line(epigraph)==1590 and sel.ledger.line(ferrero_end-1)==1606,'Ferrero epigraph boundaries')
    body_starts=[]
    for pnum,a,b in [(1,intro,part2),(2,part2,notes)]:
        candidates=[(i,selfline.strip()) for i,selfline in enumerate(sel.lines,1) if a<=i<b and re.fullmatch(r'CHAPTER [IVX]+',selfline.strip())]
        require(len(candidates)==(4 if pnum==1 else 8),f'PU part {pnum} chapters: {candidates}')
        if pnum==1:
            body_starts.append(('pu-1-intro','Introduction',intro,candidates[0][0], '1911', 'year',pnum,'Introduction'))
        for k,(ln,head) in enumerate(candidates):
            stop=candidates[k+1][0] if k+1<len(candidates) else b
            code=k+1
            title_at=ln+1
            while title_at<stop and not sel.lines[title_at-1].strip():title_at+=1
            title_lines=[]
            for j in range(title_at,stop):
                value=sel.lines[j-1].strip()
                if not value:break
                title_lines.append(value)
            require(title_lines,f'PU chapter title absent, {pnum}.{code}')
            title=' '.join(title_lines)
            # The chapter heading and its wrapped title are locators.
            sel.add(sel.lf(ln),sel.lf(title_at+len(title_lines)),'heading',part=pnum,chapter=code)
            sel.headings.append(dict(source=65903,part=pnum,chapter=code,title=title,lf_line=ln))
            body_starts.append((f'pu-{pnum}-{code:02d}',title, title_at+len(title_lines),stop,
                                '1911' if pnum==1 else '1912','year',pnum,f'Ch. {ROMANS[code-1]}'))
    # Part headings are selected for exclusion without crossing kept units.
    sel.add(sel.lf(part1),sel.lf(intro),'heading',part=1)
    sel.add(sel.lf(part2),sel.lf(part2+1),'heading',part=2)
    # Exclude Introduction heading, not the prose that follows it.
    sel.add(sel.lf(intro),sel.lf(intro+1),'heading',part=1,chapter='Introduction')
    for uid,title,first,stop,date,prec,pnum,which in body_starts:
        if uid=='pu-1-intro':first=sel.ledger.line(epigraph)
        a=sel.lf(first);b=sel.lf(stop)
        # Boundary for final chapter in each part is already a kept-block end.
        sel.keeps.append((a,b))
        sel.units.append(dict(unit_id=uid,label=title,date=date,date_precision=prec,
                              date_source='external German original',locator=f'Psychology of the Unconscious (1916), Pt {ROMANS[pnum-1]}, {which} — {title}',
                              work=work,source=65903,raw_lf_range=[first,stop-1],_start=a,_end=b))
    footnotes=list(re.compile(r'(?m)^Footnote (\d+):[ \t]*$').finditer(s,sel.lf(notes),sel.lf(index)))
    require(len(footnotes)==856,f'PU footnotes {len(footnotes)} != 856')
    require([int(m[1]) for m in footnotes]==list(range(1,857)),'PU note number sequence')
    # NOTES section is excluded as one semantic note collection; each note individually logged.
    for i,m in enumerate(footnotes):
        bound=footnotes[i+1].start() if i+1<len(footnotes) else sel.lf(index)
        sel.add(m.start(),bound,'note_body',note=int(m[1]))
    markers=list(re.finditer(r'\[(\d+)\]',s))
    # Translator introduction's [1]–[3] are in discarded front matter.
    body_markers=[m for m in markers if any(a<=m.start()<b for a,b in sel.keeps)]
    require(len(markers)==859 and len(body_markers)==855,'PU marker survey mismatch')
    labels=Counter(int(m[1]) for m in body_markers)
    missing=[n for n in range(4,857) if labels[n]==0]
    extra=[(n,labels[n]) for n in sorted(labels) if labels[n]>1 or n>856]
    for number in missing:
        occurrences=[m for m in markers if int(m[1])==number]
        sel.pending.append(dict(kind='note_marker_missing_from_jung_body',number=number,
                                exact_marker=f'[{number}]',source_locations=[sel.ledger.line(m.start()) for m in occurrences],
                                exact_contexts=[s[max(0,m.start()-70):m.end()+70] for m in occurrences],
                                status='ACCEPTED',reason='Marker occurs only in excluded source apparatus; no Jung-body occurrence; owner accepted'))
    for number,count in extra:
        occurrences=[m for m in body_markers if int(m[1])==number]
        for m in occurrences[1:]:
            sel.pending.append(dict(kind='duplicate_note_marker',number=number,exact_marker=m.group(0),lf_line=sel.ledger.line(m.start()),
                                    exact_context=s[max(0,m.start()-60):m.end()+60],
                                    all_occurrence_lf_lines=[sel.ledger.line(o.start()) for o in occurrences],
                                    context_sha256=sha(s[max(0,m.start()-60):m.end()+60]),
                                    status='ACCEPTED',reason='Second body occurrence; owner accepted exact-marker exception'))
    require(missing==[856] and extra==[(235,2),(443,2),(787,2)],'Unexpected PU marker discrepancy')
    for exception in sel.pending:
        contexts=exception.get('exact_contexts',[exception.get('exact_context')])
        for context in contexts: unique(s,context)
    sel.note_reconciliation.update(note_labels=856,body_markers=len(body_markers),duplicate_labels=[235,443,787],missing_body_labels=[856],marker_bijection=False)
    for m in body_markers:sel.add(m.start(),m.end(),'note_marker',note=int(m[1]))
    sel.strip_illustrations()
    first=sel.lf(note_line); cont=sel.lf(cont_line)
    env_start,env_end=envelope(s)
    translator=unique(s,'\n                           TRANSLATOR’S NOTE\n')+1
    translator_intro=unique(s,'\n       AN INTRODUCTION TO PSYCHOANALYSIS AND ANALYTIC PSYCHOLOGY\n')+1
    transcriber=unique(s,'\n                           TRANSCRIBER’S NOTES\n')+1
    boundaries=[(0,'gutenberg_header'),(env_start,'front_matter'),(translator,'translator_note'),
                (translator_intro,'translator_introduction'),(first,'heading'),(cont,'contents'),
                (sel.lf(part1),'heading'),(sel.lf(notes),'note_heading'),
                (sel.lf(index),'index'),(transcriber,'transcriber'),(env_end,'gutenberg_footer')]
    sel.complement(lambda a,b: categorise(a,b,boundaries))


def tp(sel):
    s=sel.s;work='The Theory of Psychoanalysis'
    intro=sel.find_line('INTRODUCTION',180,205)
    index=sel.find_line('INDEX',5100,5180)
    chapters=[(i, line.strip()) for i,line in enumerate(sel.lines,1) if intro<i<index and re.fullmatch(r'CHAPTER [IVX]+',line.strip())]
    require([x[1] for x in chapters]==[f'CHAPTER {r}' for r in ROMANS[:10]],'TP chapter order')
    sel.add(sel.lf(intro),sel.lf(intro+1),'heading')
    sel.keeps.append((sel.lf(intro+1),sel.lf(chapters[0][0])))
    sel.units.append(dict(unit_id='tp-intro',label='Introduction',date='1912-09',date_precision='month',
                          date_source='Jung Introduction, lecture month',locator='Theory of Psychoanalysis (1915), Introduction',
                          work=work,source=66041,raw_lf_range=[intro+1,chapters[0][0]-1],_start=sel.lf(intro+1),_end=sel.lf(chapters[0][0])))
    for j,(ln,name) in enumerate(chapters):
        stop=chapters[j+1][0] if j+1<len(chapters) else index
        title_at=ln+1
        while title_at<stop and not sel.lines[title_at-1].strip():title_at+=1
        title=sel.lines[title_at-1].strip()
        require(bool(title),f'TP missing chapter title {j+1}')
        sel.add(sel.lf(ln),sel.lf(title_at+1),'heading',chapter=j+1)
        sel.headings.append(dict(source=66041,chapter=j+1,title=title,lf_line=ln))
        a=sel.lf(title_at+1);b=sel.lf(stop)
        sel.keeps.append((a,b))
        sel.units.append(dict(unit_id=f'tp-{j+1:02d}',label=title,date='1912-09',date_precision='month',
                              date_source='Jung Introduction, lecture month',locator=f'Theory of Psychoanalysis (1915), Ch. {ROMANS[j]} — {title}',
                              work=work,source=66041,raw_lf_range=[title_at+1,stop-1],_start=a,_end=b))
    footnotes=list(re.compile(r'(?m)^Footnote (\d+):[ \t]*$').finditer(s,sel.lf(intro),sel.lf(index)))
    require(len(footnotes)==13,'TP note count')
    require([int(m[1]) for m in footnotes]==list(range(1,14)),'TP note sequence')
    for i,m in enumerate(footnotes):
        next_head=min((sel.lf(ln) for ln,_ in chapters if sel.lf(ln)>m.start()),default=sel.lf(index))
        nxt=footnotes[i+1].start() if i+1<len(footnotes) and footnotes[i+1].start()<next_head else next_head
        sel.add(m.start(),nxt,'note_body',note=int(m[1]))
    markers=list(re.compile(r'\[(\d+)\]').finditer(s,sel.lf(intro),sel.lf(index)))
    require(len(markers)==13,'TP note marker count')
    require([int(m[1]) for m in markers]==list(range(1,14)),'TP note marker bijection')
    sel.note_reconciliation.update(note_labels=13,marker_bijection=True)
    for m in markers:sel.add(m.start(),m.end(),'note_marker',note=int(m[1]))
    env_start,env_end=envelope(s)
    contents=unique(s,'\n                                CONTENTS\n')+1
    transcriber=unique(s,' ● Transcriber’s Notes:')
    boundaries=[(0,'gutenberg_header'),(env_start,'front_matter'),(contents,'contents'),
                (sel.lf(intro),'heading'),(sel.lf(index),'index'),(transcriber,'transcriber'),
                (env_end,'gutenberg_footer')]
    sel.complement(lambda a,b: categorise(a,b,boundaries))



# Displayed arithmetic is a number/calculation on its own line(s), apart from
# running prose, with a paragraph boundary. A wrapped arithmetic continuation
# inside a sentence is not separately displayed arithmetic.
ARITH_EQUATION = re.compile(r'(?<!\w)\d+(?:[·.,]\d+)?\s*(?:\+|[−-]|×|÷|=)\s*\d')
ARITH_ROW = re.compile(r'^\s*\d+(?:[·.,]\d+)?(?:[ \t]{2,}\d+(?:[·.,]\d+)?)+[.]?\s*$')
ARITH_RULE = re.compile(r'^\s*(?:_{2,}|[-+|]{6,})\s*$')
NUMERIC_LINE = re.compile(r'^\s*\d+(?:[·.,]\d+)?[.]?\s*$')
CONTAMINATION = {
    'gutenberg_header': ['*** START OF THE PROJECT GUTENBERG EBOOK'],
    'gutenberg_footer': ['*** END OF THE PROJECT GUTENBERG EBOOK','Project Gutenberg', 'www.gutenberg.org'],
    'front_matter': ['NERVOUS AND MENTAL DISEASE\n    MONOGRAPH SERIES', 'PRINTED IN GREAT BRITAIN.', 'All rights reserved'],
    'heading': ['FOREWORD TO CHAPTER XIV', "AUTHOR’S NOTE\n", "AUTHOR'S PREFACE TO SECOND EDITION", "AUTHOR'S PREFACE TO FIRST EDITION", 'CHAPTER XIV\n\nTHE PSYCHOLOGY OF THE UNCONSCIOUS PROCESSES'],
    'part_heading': ['\nPART I\n', 'PART II.[201]', '\nPART II.\n'],
    'note_heading': ['FOOTNOTES:', '\n                                 NOTES\n'],
    'note_marker': [], # additionally checked by independent numeric bracket pattern
    'bibliography': ['LITERATURE.\n', '1. FREUD. "Die Traumdeutung," II Auflage.', '14. "Associations d\'idées Familiales,"'],
    'letter_loy': ['_From Dr. Loÿ._'],
    'letter_dateline': ['    28th January, 1913.', '    4th February, 1913.', '    11th February, 1913.', '    18th February, 1913.', '    March, 1913.'],
    'note_body': ['[Footnote ', 'Footnote 1:', 'Footnote 2:', 'FOOTNOTES:'],
    'illustration': ['[Illustration'],
    'editor_preface': ["EDITOR'S PREFACE TO SECOND EDITION", 'CONSTANCE E. LONG.'],
    'translator_note': ['TRANSLATOR’S NOTE'],
    'translator_introduction': ['BEATRICE M. HINKLE.','AN INTRODUCTION TO PSYCHOANALYSIS AND ANALYTIC PSYCHOLOGY'],
    'contents': ['CONTENTS\n', 'INDEX\n'],
    'transcriber': ['Transcriber notes:', 'Transcriber’s Notes:', 'TRANSCRIBER’S NOTES'],
    'correspondence_heading': ['CORRESPONDENCE BETWEEN DR. JUNG AND DR. LOY', '_From Dr. Loÿ._'],
    'table': ['--------+--------', '    |     ', 'He is born on                          26 II.','26. II.     =     262'],
    'index': ['Zürich school, 355', ' Aitareyopanishad, 178', ' Abreagieren, 5'],
}

def audit_kept(sel):
    rendered='\n\n'.join(u['clean_text'] for u in sel.units)
    hits={category:contamination(rendered,terms) for category,terms in CONTAMINATION.items()}
    sel.contamination_hits={k:v for k,v in hits.items() if v}
    require(not sel.contamination_hits,f'pg{sel.number}: contamination {sel.contamination_hits}')
    require(not re.search(r'\[\d+\]|(?m:^\s*Footnote \d+:)',rendered),f'pg{sel.number}: note survives')
    require('|' not in rendered,f'pg{sel.number}: vertical table rule survives')
    for u in sel.units:
        lines=u['clean_text'].splitlines()
        for i,line in enumerate(lines):
            v=line.strip()
            if not v: continue
            before=lines[i-1].strip() if i else ''
            after=lines[i+1].strip() if i+1<len(lines) else ''
            # Only a stand-alone arithmetic expression, separated from ordinary prose.
            isolated=(not before and not after)
            numeric_display = bool(ARITH_EQUATION.search(v) and (isolated or line.startswith(' ')) and not re.search(r'[A-Za-z]{3,}',v))
            numeric_column = bool(NUMERIC_LINE.fullmatch(v) and (NUMERIC_LINE.fullmatch(before) or NUMERIC_LINE.fullmatch(after) or ARITH_RULE.fullmatch(before) or ARITH_RULE.fullmatch(after)))
            if numeric_display or numeric_column or ARITH_ROW.fullmatch(v) or ARITH_RULE.fullmatch(v):
                sel.arithmetic_hits.append(dict(unit=u['unit_id'],unit_lf_line=i+1,sha256=sha(line)))
    require(not sel.arithmetic_hits,f'pg{sel.number}: displayed arithmetic detected: {sel.arithmetic_hits}')
    if sel.number==48225:
        require('146 + 6 = 152.' in rendered,'Authorised prose arithmetic LF 8221 lost')
    # Independent check against surviving table rules in all three books.
    require(not re.search(r'(?m)^\s*[-+|]{8,}\s*$',rendered),f'pg{sel.number}: ruled table survives')


FERRERO_CITATION = '         _Les Lois Psychologiques du Symbolisme—1895. Preface, p. viii._\n'
FERRERO_OPENING = '“_Therefore theory, which gives to facts their value and significance,\nis often very useful, even if it is partially false, for it throws light\non phenomena which no one observed, it forces an examination, from many\nangles, of facts which no one had hitherto studied, and it gives the\nimpulse for more extended and more productive researches._\n\n“_It is, therefore, a moral duty for the man of science to expose\nhimself to the risk of committing error and to submit to criticism, in\norder that science may continue to progress. A writer has attacked the\nauthor for this very severely, saying, here is a scientific ideal very\nlimited and very paltry. But those who are endowed with a mind\nsufficiently serious and impersonal as not to believe that all that they\nwrite is the expression of truth absolute and eternal, approve of this\ntheory which places the aims of science well above the miserable vanity\nand paltry ‘amour propre’ of the scientist._”—GUGLIELMO FERRERO.\n\n         _Les Lois Psychologiques du Symbolisme—1895. Preface, p. viii._\n'
HEADING_INVENTORY = {48225: {'cp-01': [(1270,
                    '_Case of Miss Elise K._, aged 40, single; book-keeper in a large\n'
                    'business; no hereditary taint, except that it is alleged a brother\n',
                    '_Case of Miss Elise K._'),
                   (1664,
                    '_Summary._--Miss Elise K. is a psychopathic defective with a tendency\n'
                    'to hysteria. Under the influence of nervous exhaustion she suffers from\n',
                    '_Summary._'),
                   (1703,
                    'CASE OF SOMNAMBULISM IN A PERSON WITH NEUROPATHIC INHERITANCE\n(SPIRITUALISTIC MEDIUM).\n',
                    'CASE OF SOMNAMBULISM IN A PERSON WITH NEUROPATHIC INHERITANCE\n(SPIRITUALISTIC MEDIUM).'),
                   (2182,
                    'DEVELOPMENT OF THE SOMNAMBULIC PERSONALITIES.\n',
                    'DEVELOPMENT OF THE SOMNAMBULIC PERSONALITIES.'),
                   (2508,
                    '_Mystic Science._--In reference to scientific questions S. W. put\n'
                    'forward numerous suggestions. Generally towards the end of the séances\n',
                    '_Mystic Science._'),
                   (2559,
                    '1. _The Magnesor Group._--The so-called powers of Light descend in\n'
                    'direct line from Magnesor, but slightly influenced by the dark side. The\n',
                    '1. _The Magnesor Group._'),
                   (2576,
                    '2. _Hypnos Group._--_Hypnos_ and _Hyfonismus_ are powers which only\n'
                    'dwell within certain beings, in those who are in a position to exert\n',
                    '2. _Hypnos Group._'),
                   (2584,
                    '3. _The Connesor Group._--Connesor is the opposite pole of Magnesor. It\n'
                    'is the dark and wicked power equal in intensity to the good power of\n',
                    '3. _The Connesor Group._'),
                   (2619,
                    '_Conclusion._--The really interesting and valuable séances came to an\n'
                    'end with the production of the system of powers. Before this a gradual\n',
                    '_Conclusion._'),
                   (2761,
                    "_Semi-Somnambulism._--In S. W.'s case the following condition was\n"
                    'indicated by the term semi-somnambulism. For some time after and before\n',
                    '_Semi-Somnambulism._'),
                   (2793, 'AUTOMATISMS.\n', 'AUTOMATISMS.'),
                   (2808,
                    '1. _Automatic Movements of the Table._--Before the patient came\n'
                    'under my observation she had been influenced by the suggestion of\n',
                    '1. _Automatic Movements of the Table._'),
                   (2945, 'THIRD DAY.\n', 'THIRD DAY.'),
                   (2981, 'FOURTH DAY.\n', 'FOURTH DAY.'),
                   (3042,
                    '2. _Automatic Writing._--A second automatic phenomenon, which at\n'
                    'the outset corresponds to a higher degree of partial hypnosis, is\n',
                    '2. _Automatic Writing._'),
                   (3083,
                    '3. _The Hallucinations._--The nature of the passing into somnambulism\n'
                    'in the second séance is of psychological importance. As stated, the\n',
                    '3. _The Hallucinations._'),
                   (3272, 'THE CHANGE IN CHARACTER.\n', 'THE CHANGE IN CHARACTER.'),
                   (3560, 'RELATION TO THE HYSTERICAL ATTACK.\n', 'RELATION TO THE HYSTERICAL ATTACK.'),
                   (3581,
                    '1. _Irruption of Partial Hypnosis._--Janet observes that the\n'
                    'subconscious automatisms have a hypnotic influence and can bring about\n',
                    '1. _Irruption of Partial Hypnosis._'),
                   (3598,
                    '2. _The Psychic Stimulation._--It is told of Bettina Brentano that the\n'
                    'first time she met Goethe she suddenly fell asleep on his knee.[86]\n',
                    '2. _The Psychic Stimulation._'),
                   (3804,
                    'RELATIONSHIP TO THE UNCONSCIOUS PERSONALITY.\n',
                    'RELATIONSHIP TO THE UNCONSCIOUS PERSONALITY.'),
                   (3849, 'COURSE.\n', 'COURSE.'),
                   (3896,
                    'THE UNCONSCIOUS ADDITIONAL CREATIVE WORK.\n',
                    'THE UNCONSCIOUS ADDITIONAL CREATIVE WORK.'),
                   (3943,
                    '1. _The picture enters consciousness without any intervention of the\n'
                    'sense-spheres (intra-psychically)._ It is an inrushing idea whose\n'
                    'causal sequence is hidden within the individual. In so far cryptomnesia\n',
                    '1. _The picture enters consciousness without any intervention of the\n'
                    'sense-spheres (intra-psychically)._'),
                   (4095,
                    '2. _The cryptomnesic image arrives at consciousness through the senses\n'
                    '(as a hallucination)._ Helen Smith is the classic example of this kind.\n'
                    'I refer to the case mentioned on the date "18 Mars."[119]\n',
                    '2. _The cryptomnesic image arrives at consciousness through the senses\n'
                    '(as a hallucination)._'),
                   (4099,
                    '3. _The image arrives at consciousness by motor automatism._ H. Smith\n'
                    'had lost her valuable brooch, which she was anxiously looking for\n',
                    '3. _The image arrives at consciousness by motor automatism._')],
         'cp-02': [(4591, 'LECTURE I[125]\n', 'LECTURE I'),
                   (4728,
                    'I.--AN EXAMPLE OF A NORMAL REACTION TYPE.\n',
                    'I.--AN EXAMPLE OF A NORMAL REACTION TYPE.'),
                   (4769,
                    'II.--AN EXAMPLE OF AN HYSTERICAL REACTION TYPE.\n',
                    'II.--AN EXAMPLE OF AN HYSTERICAL REACTION TYPE.'),
                   (5184,
                    'THE PROBABLE AVERAGE OF THE REACTION TIME.\n',
                    'THE PROBABLE AVERAGE OF THE REACTION TIME.'),
                   (5201,
                    'THE AVERAGE COMPLEX-INDICATORS FOR EACH REACTION.\n',
                    'THE AVERAGE COMPLEX-INDICATORS FOR EACH REACTION.'),
                   (5254, 'IMPERFECT REPRODUCTIONS WHICH OCCUR.\n', 'IMPERFECT REPRODUCTIONS WHICH OCCUR.'),
                   (5278, 'IMPERFECT REPRODUCTIONS.\n', 'IMPERFECT REPRODUCTIONS.'),
                   (5556, 'LECTURE II\n', 'LECTURE II'),
                   (5558, 'THE FAMILIAL CONSTELLATIONS\n', 'THE FAMILIAL CONSTELLATIONS'),
                   (5980, 'LECTURE III\n', 'LECTURE III'),
                   (5982,
                    'EXPERIENCES CONCERNING THE PSYCHIC LIFE OF THE CHILD[142]\n',
                    'EXPERIENCES CONCERNING THE PSYCHIC LIFE OF THE CHILD')],
         'cp-04': [(7696, 'AURAL WITNESSES.\n', 'AURAL WITNESSES.'),
                   (7698,
                    '_Witness I._--"M. dreamed that she and Lina P. had gone swimming with\n'
                    'our teacher. After they had swum out in the lake pretty far, M. said she\n',
                    '_Witness I._'),
                   (7717,
                    '_Remarks._--The roundabout story concerning the want of room in the\n'
                    'swimming-bath is absent; Marie goes direct with her teacher to the bath.\n',
                    '_Remarks._'),
                   (7744,
                    '_Witness II._--M. dreamt she had gone bathing with L. P. and the\n'
                    'teacher. Far out in the lake M. said to the teacher that her leg was\n',
                    '_Witness II._'),
                   (7769,
                    '_Remarks._--The narrator pays special attention to the getting up, but\n'
                    'is uncertain whether in the original it referred to getting up on the\n',
                    '_Remarks._'),
                   (7792,
                    '_Witness III._--M. told me she had dreamt: Once I went to the baths but\n'
                    'there was no room for me. The teacher took me into his dressing-room.\n',
                    '_Witness III._'),
                   (7813,
                    '_Remarks._--The undressing together now takes place in the narrow\n'
                    'space of the dressing-room at the baths. The want of dress on the ship\n',
                    '_Remarks._'),
                   (7865, 'HEARSAY EVIDENCE.\n', 'HEARSAY EVIDENCE.'),
                   (7890,
                    '_Remarks._--The undressing in the swimming-bath is properly detailed.\n'
                    'The union in the water receives a further simplification for which the\n',
                    '_Remarks._'),
                   (7914,
                    '_Remarks._--Note that in this story the improper scene is inserted in\n'
                    'the place of the wedding ceremony, where it is as apposite as at the\n',
                    '_Remarks._'),
                   (7936,
                    '_Remarks._--Here everything is too improper to be told. Note that the\n'
                    'marriage takes place with the wife.\n',
                    '_Remarks._'),
                   (7947,
                    '_Remarks._--The personal relationship to the teacher is strongly\n'
                    'emphasised (the "favourite pupils"), likewise the want of clothing\n',
                    '_Remarks._'),
                   (7963,
                    "_Remarks._--Here Marie sits upon the teacher's back. The teacher fastens\n"
                    'the two children by ropes to the ship, from which it can be seen how\n',
                    '_Remarks._'),
                   (7986,
                    '_Remarks._--The excuse "I must leave out something here and there"\n'
                    "replaces the undressing. The teacher's want of clothing is emphasised.\n",
                    '_Remarks._'),
                   (7999,
                    '_Remarks._--The narrator approaches the basis. Marie is to lie upon the\n'
                    "teacher's back in the bathing compartment. Beyond the improper part she\n",
                    '_Remarks._'),
                   (8017,
                    '_Remarks._--The narrator is thoroughgoing. (He told her simply she was\n'
                    'his darling. He kissed her and said he would not go home to his wife.)\n',
                    '_Remarks._'),
                   (8026, 'EPICRISIS.\n', 'EPICRISIS.')],
         'cp-13-intro': [(12281, 'INTRODUCTION\n', 'INTRODUCTION')],
         'cp-14': [(13799,
                    '_Being a Survey of the Modern Theory and Method of Analytical Psychology_\n',
                    '_Being a Survey of the Modern Theory and Method of Analytical Psychology_'),
                   (13802, 'I.--THE BEGINNINGS OF PSYCHOANALYSIS\n', 'I.--THE BEGINNINGS OF PSYCHOANALYSIS'),
                   (14228, 'II.--THE SEXUAL THEORY.\n', 'II.--THE SEXUAL THEORY.'),
                   (14694,
                    'III.--THE OTHER VIEWPOINT: THE WILL TO POWER.\n',
                    'III.--THE OTHER VIEWPOINT: THE WILL TO POWER.'),
                   (15042, 'IV.--THE TWO TYPES OF PSYCHOLOGY.\n', 'IV.--THE TWO TYPES OF PSYCHOLOGY.'),
                   (15613,
                    'V.--THE PERSONAL AND THE IMPERSONAL UNCONSCIOUS\n',
                    'V.--THE PERSONAL AND THE IMPERSONAL UNCONSCIOUS'),
                   (15918,
                    'VI.--THE SYNTHETIC OR CONSTRUCTIVE METHOD\n',
                    'VI.--THE SYNTHETIC OR CONSTRUCTIVE METHOD'),
                   (15954,
                    '1. _Stream._--It forms a boundary that is difficult to cross. I must\n'
                    'surmount an obstacle; I suppose it refers to the fact that I am getting\n',
                    '1. _Stream._'),
                   (15958,
                    '2. _Ford._--An opportunity for getting safely across, a possible\n'
                    'way; otherwise the stream would be too difficult. The possibility of\n',
                    '2. _Ford._'),
                   (15962,
                    '3. _Crab._--The crab lay quite hidden in the water; I did not see it at\n'
                    'first. Cancer is a fearful incurable illness. (A series of recollections\n',
                    '3. _Crab._'),
                   (15997,
                    'VII.--ANALYTICAL (CAUSAL-REDUCTIVE) INTERPRETATION.[243]\n',
                    'VII.--ANALYTICAL (CAUSAL-REDUCTIVE) INTERPRETATION.'),
                   (16073,
                    'VIII.--THE SYNTHETIC (CONSTRUCTIVE) INTERPRETATION.\n',
                    'VIII.--THE SYNTHETIC (CONSTRUCTIVE) INTERPRETATION.'),
                   (16233,
                    'IX.--THE DOMINANTS OF THE SUPER-PERSONAL UNCONSCIOUS.\n',
                    'IX.--THE DOMINANTS OF THE SUPER-PERSONAL UNCONSCIOUS.'),
                   (16599,
                    'X.--THE DEVELOPMENT OF THE TYPES OF INTROVERSION AND EXTROVERSION IN THE\n'
                    'ANALYTICAL PROCESS.\n',
                    'X.--THE DEVELOPMENT OF THE TYPES OF INTROVERSION AND EXTROVERSION IN THE\n'
                    'ANALYTICAL PROCESS.'),
                   (16761, 'XI.--GENERAL REMARKS ON THE THERAPY.\n', 'XI.--GENERAL REMARKS ON THE THERAPY.'),
                   (16827, 'CONCLUSION.\n', 'CONCLUSION.')],
         'cp-15': [(16955,
                    'I.--THE DISTINCTION BETWEEN THE PERSONAL AND THE IMPERSONAL UNCONSCIOUS\n',
                    'I.--THE DISTINCTION BETWEEN THE PERSONAL AND THE IMPERSONAL UNCONSCIOUS'),
                   (17110,
                    'II--THE CONSEQUENCES OF THE ASSIMILATION OF THE UNCONSCIOUS.\n',
                    'II--THE CONSEQUENCES OF THE ASSIMILATION OF THE UNCONSCIOUS.'),
                   (17331,
                    'III.--THE INDIVIDUAL AS AN EXCERPT OF THE COLLECTIVE PSYCHE.\n',
                    'III.--THE INDIVIDUAL AS AN EXCERPT OF THE COLLECTIVE PSYCHE.'),
                   (17438,
                    'IV.--THE ENDEAVOURS TO FREE THE INDIVIDUALITY FROM THE COLLECTIVE PSYCHE.\n',
                    'IV.--THE ENDEAVOURS TO FREE THE INDIVIDUALITY FROM THE COLLECTIVE PSYCHE.'),
                   (17440,
                    '1. _The Regressive Restoration of the Persona._\n',
                    '1. _The Regressive Restoration of the Persona._'),
                   (17531,
                    '2. _The Identification with the Collective Psyche._\n',
                    '2. _The Identification with the Collective Psyche._'),
                   (17581,
                    'V.--LEADING PRINCIPLES FOR THE TREATMENT OF COLLECTIVE IDENTITY.\n',
                    'V.--LEADING PRINCIPLES FOR THE TREATMENT OF COLLECTIVE IDENTITY.'),
                   (17955, 'SUMMARY.\n', 'SUMMARY.'),
                   (17957,
                    'A. _Psychological Material must be divided into_ CONSCIOUS _and_\nUNCONSCIOUS _Contents_.\n',
                    'A. _Psychological Material must be divided into_ CONSCIOUS _and_\nUNCONSCIOUS _Contents_.'),
                   (17973, 'B. _The Composition of the Persona._\n', 'B. _The Composition of the Persona._'),
                   (17985,
                    'C. _The Composition of the Collective Psyche._\n',
                    'C. _The Composition of the Collective Psyche._'),
                   (18008, 'D. _What is Individual._\n', 'D. _What is Individual._'),
                   (18024,
                    'E. _We must divide the Conscious and Unconscious Contents into\n'
                    'Individualistic and Collectivistic._\n',
                    'E. _We must divide the Conscious and Unconscious Contents into\n'
                    'Individualistic and Collectivistic._')],
         'cp-03': [(7017,
                    '_Case 1._--A well-preserved woman of 55; dressed poorly but carefully\n'
                    'in black with a certain elegance, the hair carefully dressed; a polite,\n',
                    '_Case 1._'),
                   (7074,
                    '_Case 2._--A man of thirty-four of small build and with a sensible,\n'
                    'kindly expression. He is easily embarrassed, blushes often. He came for\n',
                    '_Case 2._'),
                   (7183,
                    '_Case 3._--A thirty-six year old peasant woman, of average intelligence,\n'
                    'healthy appearance and robust build, mother of three healthy children.\n',
                    '_Case 3._'),
                   (7362,
                    '_Case 4._--An eight year old boy, intelligent, rather delicate-looking,\n'
                    'is brought to me by his mother, on account of enuresis. During the\n',
                    '_Case 4._')]},
 65903: {},
 66041: {'tp-01': [(322,
                    '                A Change in the Theory of Psychoanalysis\n',
                    'A Change in the Theory of Psychoanalysis'),
                   (350, '                          The Traumatic Theory\n', 'The Traumatic Theory'),
                   (403,
                    '                    The Traumatic Theory Criticized\n',
                    'The Traumatic Theory Criticized'),
                   (445,
                    '                     The Conception of “Repression”\n',
                    'The Conception of “Repression”'),
                   (544,
                    '                The Theory of Sexual Trauma in Childhood\n',
                    'The Theory of Sexual Trauma in Childhood'),
                   (573,
                    '                   Theory of Sexual Trauma Abandoned\n',
                    'Theory of Sexual Trauma Abandoned'),
                   (609,
                    '                   The Predisposition for the Trauma\n',
                    'The Predisposition for the Trauma'),
                   (702,
                    '                    The Sexual Element in the Trauma\n',
                    'The Sexual Element in the Trauma'),
                   (743, '                     The Infantile Sexual Phantasy\n', 'The Infantile Sexual Phantasy')],
         'tp-02': [(825,
                    '                  Objections to the Sexual Hypothesis\n',
                    'Objections to the Sexual Hypothesis'),
                   (879, '                      The Conception of Sexuality\n', 'The Conception of Sexuality'),
                   (939,
                    '                    The “Sexuality” of the Suckling\n',
                    'The “Sexuality” of the Suckling'),
                   (1044,
                    '             The Polymorphic Perverse Sexuality of Infancy\n',
                    'The Polymorphic Perverse Sexuality of Infancy'),
                   (1093,
                    '            The Sexual Components as Energic Manifestations\n',
                    'The Sexual Components as Energic Manifestations')],
         'tp-03': [(1220, '                      The Energic Theory of Libido\n', 'The Energic Theory of Libido'),
                   (1258,
                    '                 The Conception of Unconscious Phantasy\n',
                    'The Conception of Unconscious Phantasy'),
                   (1277, '                         The Sexual Terminology\n', 'The Sexual Terminology'),
                   (1388, '                        The Three Phases of Life\n', 'The Three Phases of Life'),
                   (1434,
                    '           The Sexual Definition of Libido Must be Abandoned\n',
                    'The Sexual Definition of Libido Must be Abandoned'),
                   (1493,
                    '                The Problem of Libido in Dementia Præcox\n',
                    'The Problem of Libido in Dementia Præcox'),
                   (1595,
                    '                    The Genetic Conception of Libido\n',
                    'The Genetic Conception of Libido')],
         'tp-04': [(1878,
                    '                The Infantile Sexual Etiology Criticized\n',
                    'The Infantile Sexual Etiology Criticized'),
                   (1958,
                    '                    The Traumatic Theory—A False Way\n',
                    'The Traumatic Theory—A False Way'),
                   (1988,
                    '                Retardation of the Emotional Development\n',
                    'Retardation of the Emotional Development'),
                   (2013, '                              Introversion\n', 'Introversion'),
                   (2033, '                       The Complex of the Parents\n', 'The Complex of the Parents'),
                   (2148, '                       Infantile Mental Attitude\n', 'Infantile Mental Attitude'),
                   (2175, '                          Unconscious Phantasy\n', 'Unconscious Phantasy')],
         'tp-06': [(2404, '                      The Method of Dream Analysis\n', 'The Method of Dream Analysis')],
         'tp-07': [(2781,
                    '                   The Problems of the Incest-Complex\n',
                    'The Problems of the Incest-Complex')],
         'tp-08': [(2983, '                        The Regression of Libido\n', 'The Regression of Libido'),
                   (3055,
                    '                    The Infantile Amnesia Criticized\n',
                    'The Infantile Amnesia Criticized'),
                   (3079,
                    '                  The Latent Sexual Period Criticized\n',
                    'The Latent Sexual Period Criticized'),
                   (3148,
                    '              Further Remarks on the Etiology of Neurosis\n',
                    'Further Remarks on the Etiology of Neurosis'),
                   (3172,
                    '           The Etiological Significance of the Actual Present\n',
                    'The Etiological Significance of the Actual Present'),
                   (3257,
                    '         The Etiological Significance of Failure of Adaptation\n',
                    'The Etiological Significance of Failure of Adaptation'),
                   (3602,
                    '                The Significance of the Actual Conflict\n',
                    'The Significance of the Actual Conflict'),
                   (3656,
                    '          The Etiological Significance of Phantasy Criticized\n',
                    'The Etiological Significance of Phantasy Criticized')],
         'tp-09': [(3934,
                    '                     The Conception of Transference\n',
                    'The Conception of Transference'),
                   (4004, '                     Confession and Psychoanalysis\n', 'Confession and Psychoanalysis'),
                   (4071,
                    '                    The Analysis of the Transference\n',
                    'The Analysis of the Transference'),
                   (4187, '                      The Problem of Self-Analysis\n', 'The Problem of Self-Analysis'),
                   (4210, '                         The Analysis of Dreams\n', 'The Analysis of Dreams')],
         'tp-10': [(4348, '                     A Case of Neurosis in a Child\n', 'A Case of Neurosis in a Child'),
                   (4355, '                               Anamnesis\n', 'Anamnesis'),
                   (4413, '                           Analytic Treatment\n', 'Analytic Treatment')]}}
EXPECTED_HEADING_COUNTS = {48225: {'cp-01': 26,
         'cp-02': 11,
         'cp-04': 17,
         'cp-13-intro': 1,
         'cp-14': 16,
         'cp-15': 13,
         'cp-03': 4,
         'cp-preface-2': 0,
         'cp-preface-1': 0,
         'cp-05': 0,
         'cp-06': 0,
         'cp-07': 0,
         'cp-08': 0,
         'cp-09-ii': 0,
         'cp-09-iv': 0,
         'cp-09-vi': 0,
         'cp-09-viii': 0,
         'cp-09-x': 0,
         'cp-10': 0,
         'cp-11': 0,
         'cp-12': 0,
         'cp-13-1': 0,
         'cp-13-2': 0,
         'cp-14-foreword': 0},
 65903: {'pu-note': 0,
         'pu-1-intro': 0,
         'pu-1-01': 0,
         'pu-1-02': 0,
         'pu-1-03': 0,
         'pu-1-04': 0,
         'pu-2-01': 0,
         'pu-2-02': 0,
         'pu-2-03': 0,
         'pu-2-04': 0,
         'pu-2-05': 0,
         'pu-2-06': 0,
         'pu-2-07': 0,
         'pu-2-08': 0},
 66041: {'tp-01': 9,
         'tp-02': 5,
         'tp-03': 7,
         'tp-04': 7,
         'tp-06': 1,
         'tp-07': 1,
         'tp-08': 8,
         'tp-09': 5,
         'tp-10': 3,
         'tp-intro': 0,
         'tp-05': 0}}

def record_headings(sel):
    sel.heading_inventory=[]
    inventory=HEADING_INVENTORY[sel.number]
    counts=EXPECTED_HEADING_COUNTS[sel.number]
    require(set(counts)=={u['unit_id'] for u in sel.units},f'Heading inventory unit set pg{sel.number}')
    for u in sel.units:
        uid=u['unit_id']; a,b=u['_start'],u['_end']
        rows=inventory.get(uid,[])
        require(len(rows)==counts[uid],f'Heading inventory count {uid}: {len(rows)} != {counts[uid]}')
        for line,marker,title in rows:
            x=unique(sel.s,marker,a,b)
            require(sel.ledger.line(x)==line,f'Heading inventory line {uid}: {title!r}')
            y=x+len(marker)
            require(not any(p<y and x<q and r['category']!='note_marker' for p,q,r in sel.ledger.entries),f'Heading inventory stripped {uid}: {title!r}')
            row=dict(source=sel.number,unit_id=uid,lf_line=line,text=title,exact_marker=marker,retained=True)
            sel.heading_inventory.append(row)
            sel.headings.append(dict(source=sel.number,unit_id=uid,title=title,lf_line=line,retained=True))
        u['heading_count']=counts[uid]
    sel.removed_heading_inventory=[]
    if sel.number==48225:
        removed=[
            ('cp-02',6764,'\nLITERATURE.\n\n     1. FREUD.',1,'LITERATURE.','bibliography'),
            ('cp-13-1',12352,'\nPART I\n',1,'PART I','part_heading'),
            ('cp-13-2',13142,'PART II.[201]\n',0,'PART II.[201]','part_heading'),
            ('cp-14-foreword',13669,'\nFOREWORD TO CHAPTER XIV\n',1,'FOREWORD TO CHAPTER XIV','heading'),
        ]
        for uid,line,marker,offset,title,category in removed:
            x=unique(sel.s,marker)+offset
            require(sel.ledger.line(x)==line,f'Removed heading line {uid}')
            require(any(a<=x<b and r['category']==category for a,b,r in sel.ledger.entries),f'Removed heading strip absent {uid}')
            row=dict(source=sel.number,unit_id=uid,lf_line=line,text=title,exact_marker=marker,retained=False,category=category)
            sel.removed_heading_inventory.append(row)
            sel.headings.append(dict(source=sel.number,unit_id=uid,lf_line=line,title=title,retained=False,category=category))
    sel.headings.sort(key=lambda h:h['lf_line'])


def audit_inventory(sel):
    for u in sel.units:
        uid=u['unit_id']; clean=u['clean_text']
        rows=[r for r in sel.heading_inventory if r['unit_id']==uid]
        require(len(rows)==EXPECTED_HEADING_COUNTS[sel.number][uid],f'Heading count {uid}')
        previous=-1
        for row in rows:
            marker=re.sub(r'\[\d+\]','',row['exact_marker']).rstrip('\n')
            p=unique('\n'+clean+'\n','\n'+marker+'\n')
            require(p>previous,f'Heading order {uid}: {row["text"]}')
            previous=p
    if sel.number==65903:
        intro=next(u['clean_text'] for u in sel.units if u['unit_id']=='pu-1-intro')
        require(intro.startswith(FERRERO_OPENING), 'Ferrero opening inventory assertion: complete quotation and citation required')
        require(intro.count(FERRERO_CITATION.rstrip('\n'))==1,'Ferrero citation inventory count')
    glosses={48225:["[Greek:\nKat' exochên]"],65903:['[matriarchal]','[nocturnal journey on the sea]','[Τ]'],66041:['[Janet]']}
    rendered='\n\n'.join(u['clean_text'] for u in sel.units)
    for gloss in glosses[sel.number]:
        require(rendered.count(gloss)==1,f'Authorised gloss lost or duplicated: {gloss!r}')
    if sel.number==48225:
        for line in [5646,5652]:
            require(sel.lines[line-1].rstrip('\n') in rendered,f'Authorised prose arithmetic LF {line} lost')


# H1: frozen counts and the accepted pre-H1 unit byte hashes.
H1_COUNTS = {'cp-01': {'run_in': 16, 'standalone': 10},
 'cp-02': {'run_in': 0, 'standalone': 11},
 'cp-03': {'run_in': 4, 'standalone': 0},
 'cp-04': {'run_in': 14, 'standalone': 3},
 'cp-05': {'run_in': 0, 'standalone': 0},
 'cp-06': {'run_in': 0, 'standalone': 0},
 'cp-07': {'run_in': 0, 'standalone': 0},
 'cp-08': {'run_in': 0, 'standalone': 0},
 'cp-09-ii': {'run_in': 0, 'standalone': 0},
 'cp-09-iv': {'run_in': 0, 'standalone': 0},
 'cp-09-vi': {'run_in': 0, 'standalone': 0},
 'cp-09-viii': {'run_in': 0, 'standalone': 0},
 'cp-09-x': {'run_in': 0, 'standalone': 0},
 'cp-10': {'run_in': 0, 'standalone': 0},
 'cp-11': {'run_in': 0, 'standalone': 0},
 'cp-12': {'run_in': 0, 'standalone': 0},
 'cp-13-1': {'run_in': 0, 'standalone': 0},
 'cp-13-2': {'run_in': 0, 'standalone': 0},
 'cp-13-intro': {'run_in': 0, 'standalone': 1},
 'cp-14': {'run_in': 3, 'standalone': 13},
 'cp-14-foreword': {'run_in': 0, 'standalone': 0},
 'cp-15': {'run_in': 0, 'standalone': 13},
 'cp-preface-1': {'run_in': 0, 'standalone': 0},
 'cp-preface-2': {'run_in': 0, 'standalone': 0},
 'pu-1-01': {'run_in': 0, 'standalone': 0},
 'pu-1-02': {'run_in': 0, 'standalone': 0},
 'pu-1-03': {'run_in': 0, 'standalone': 0},
 'pu-1-04': {'run_in': 0, 'standalone': 0},
 'pu-1-intro': {'run_in': 0, 'standalone': 0},
 'pu-2-01': {'run_in': 0, 'standalone': 0},
 'pu-2-02': {'run_in': 0, 'standalone': 0},
 'pu-2-03': {'run_in': 0, 'standalone': 0},
 'pu-2-04': {'run_in': 0, 'standalone': 0},
 'pu-2-05': {'run_in': 0, 'standalone': 0},
 'pu-2-06': {'run_in': 0, 'standalone': 0},
 'pu-2-07': {'run_in': 0, 'standalone': 0},
 'pu-2-08': {'run_in': 0, 'standalone': 0},
 'pu-note': {'run_in': 0, 'standalone': 0},
 'tp-01': {'run_in': 0, 'standalone': 9},
 'tp-02': {'run_in': 0, 'standalone': 5},
 'tp-03': {'run_in': 0, 'standalone': 7},
 'tp-04': {'run_in': 0, 'standalone': 7},
 'tp-05': {'run_in': 0, 'standalone': 0},
 'tp-06': {'run_in': 0, 'standalone': 1},
 'tp-07': {'run_in': 0, 'standalone': 1},
 'tp-08': {'run_in': 0, 'standalone': 8},
 'tp-09': {'run_in': 0, 'standalone': 5},
 'tp-10': {'run_in': 0, 'standalone': 3},
 'tp-intro': {'run_in': 0, 'standalone': 0}}
H1_CLEAN_PINS = {'cp-01': '4539250290060d5c10b6db1c62c6cd9bd4f5ad199051e6ebcb3b832c3e193535',
 'cp-02': 'ef1b6b3ebc54a19ed0b4f7098a31e391843660af822b03d02b2abbc0cc22a305',
 'cp-03': 'f76e6a488a3afdc487722d28c67e67418d34d267ffe5feabf16019c469f96cb3',
 'cp-04': 'b1022fe4f4c0a8d4d6925dd5b73158fa3e220170afba1bee90625163ac390757',
 'cp-05': 'dc0231f0f75e9515a2f5515968e938e6eb9247a4ee304f674333bbd3f0bd4088',
 'cp-06': 'd6a614955f0127438f631ee2633d316425199ceff03c2247cdc37fa029b4455f',
 'cp-07': 'fb8e1a8cfc15c075bc5c86cd05a3d5dc2774e2fd837cf49813cd67f98771ccb0',
 'cp-08': 'ada1d23d14b0161722268ffc7515b12bff37bf5336ff047c7050dcc9821ac02d',
 'cp-09-ii': '0a012130946e27b7f3b264d6da3dffd467ecdf09c42875c2e0e39cfb0f14a2bd',
 'cp-09-iv': '98b25eeab49e34b7c96697390de6356f97df3585a091085080a2d500248167d6',
 'cp-09-vi': '3af85d492d5226b3825ba7846e50179c2df1ab2596e1817eea265428426bfa4b',
 'cp-09-viii': 'c94c9f1768f46bd3ab63dcb00442e21cdd31312c8beb4c64da474b79a01e807b',
 'cp-09-x': 'a6117cfc1b29041aeb08b803231bee07af5f90c610a435307b9b8797cf11ba39',
 'cp-10': 'c623bad96539e439582fd0e97556143daab2db628f305fd74ecab8d1d2f267bc',
 'cp-11': '1363edb7d029876b3848197487bf2bb16426f126e5363de76a578a10fe2c96be',
 'cp-12': '22694ecc4eb8c37f2a12a13fe80a26cc71ecce20ab31451ac87c5cc72c2d989e',
 'cp-13-1': 'dbb8dd6d3e02a9f0ea131377660e4c5459b5c40e1f899e867dd43d3e7c03a0e8',
 'cp-13-2': 'c036e039f011d36309d05c82c25e0baf86a5adccd2c1cd7c56724baa6e02cd6d',
 'cp-13-intro': 'a16b1df8cab46e1b6e0db347b30a3a214c6751173146eb207fe03cdb9d5946fb',
 'cp-14': 'b06b409f917ca6369fb6a301e266914dc7786b9cae7931833f0ff3acdee2ce1d',
 'cp-14-foreword': '41f31fff8180e4c1e60ab571f6548ad3c5e6b30cb4582ad6c5ed8bd7aab10739',
 'cp-15': '4dd6fa6e4fe87b39ff9082fb15285f0aa037b23a99bdf6550baf095045d6efe8',
 'cp-preface-1': 'f2dfff1bdbef0fca06d52dc56b663ea70595d19f0012dc6ff4c880c7f397d0a5',
 'cp-preface-2': 'a3e76ad7750ab6c4758909b16f6fec7fdd4eb841c24fa4850760ab2a5f398331',
 'pu-1-01': 'cf9c36de7d7ace254a0d7386c7053a9f048120f99242b21e8a916e62432f1a23',
 'pu-1-02': '6dad92bed163c2cfadda68905f40aa50bc59b53921c837fefaa9bfabde11ac71',
 'pu-1-03': '328e43d8c8c05f278ffa6d81a7595441092f5745f20f22096d7b25463fee8a28',
 'pu-1-04': '9ea398c57a0801bb5fd7ebaeb8e0e0daa04e8619bedf07ea9c695d741252abfe',
 'pu-1-intro': '9e481a658f56b89d3796ad363ce0008502d6be782e558b1dd49c8340668a98a8',
 'pu-2-01': 'cfa19bb9de6b54cb27e2de3d23639ecaa3a7a8bc4f642ac0cc5d1cec646d7b72',
 'pu-2-02': '99623e11fd9c008dc4edc801bc980773075df9cde1665a721d133fa436071a7a',
 'pu-2-03': '6a65975ff89d5537bf3d8d2fb130bc8ca4fa5ae811393078d7289a3634a37441',
 'pu-2-04': '6c5b18583ccaf30db83247b12742705dcfd1ef166b4cec8289bda9ae23d9ad26',
 'pu-2-05': 'dfa1c7c58a447c229eb5bff199ab8d5454bce0a410d8676d73743113de797edb',
 'pu-2-06': '51a35d566cc8c39c6c50af481eeff72a8c12eb0c5dad7c94d8b7c2af3472e4f0',
 'pu-2-07': '16e713295a914cb7bcbde33aa0103dd1c477787a45c8131fd6557a06b4059684',
 'pu-2-08': '9f0d28f315c3c5422aad641248d8a16ea76370db0823f7b32e0932153aae0c72',
 'pu-note': '4d6502eff2380fa44d6099e6042c48c504d0e2e5e1ca2f20550c51f547a2c489',
 'tp-01': '4ee30f6fec186997f446e7eb7aea3793871932ed27568dd174791d9d5f7cd6df',
 'tp-02': '130ed4d02d6bd9cf5834f29fbc12edea2a56807da7475ad2c865b763bd63332f',
 'tp-03': 'c5dd01f2a5bd64d519c5db28766c2baebdb91178f366eefee04e772ab2df600b',
 'tp-04': '2470d4836d857b99a72a2db42097fe40dac377c6e3daf5016335b489ac224924',
 'tp-05': '350782879f031126253f0713dbcdb935a0adebffdd3c23210549c6cb8b883cba',
 'tp-06': '55673296714193dc26f3d16a41c4f44e83492dcc776bde75414c3c9715c9e5f9',
 'tp-07': '6023e476314a0bbfaa54c924f7e4c49cf9980bb3747399931c0752d9a7bac544',
 'tp-08': 'a0054a83b9bb45d76e1b20ae683d31c4c3967cd7ec81fb342c14b95eaae70ff5',
 'tp-09': '026fce08960070b9d998457b8f8090ecb7fb8ca5e3534d9e46a2d8aac2279277',
 'tp-10': '9f342baffd146f094fe65f4f7ed8194cf9373c481ed033a86ddf70a29607868f',
 'tp-intro': '39d778e177ffb6d8cfa2910ac7bdb7056c0a703d3075ab38f48a43048fcb245b'}

def classify_h1(sel):
    standalone=[]; run_in=[]
    for row in sel.heading_inventory:
        uid=row['unit_id']; i=row['lf_line']-1; n=len(row['text'].splitlines())
        literal=re.sub(r'\[\d+\]','',''.join(sel.lines[i:i+n]).rstrip('\n'))
        clean=next(u['clean_text'] for u in sel.units if u['unit_id']==uid)
        own_line=literal.strip()==row['text'].strip() and not sel.lines[i+n].strip()
        if own_line:
            unique('\n'+clean+'\n','\n'+literal+'\n\n')
            standalone.append(dict(row,classification='standalone',clean_marker=literal))
        else:
            require(literal.strip().startswith(row['text'].strip()) and literal.strip()!=row['text'].strip(),f'H1 ambiguous classification {uid} {row["lf_line"]}')
            run_in.append(dict(row,classification='run_in'))
    sel.heading_inventory=standalone
    sel.run_in_inventory=run_in
    for h in sel.headings:
        if h.get('retained'):
            h['classification']='run_in' if any(h['lf_line']==r['lf_line'] for r in run_in) else 'standalone'
    for u in sel.units:
        uid=u['unit_id']; c={'standalone':sum(r['unit_id']==uid for r in standalone),'run_in':sum(r['unit_id']==uid for r in run_in)}
        require(c==H1_COUNTS[uid],f'H1 heading counts {uid}: {c}')
        require(u['clean_sha256']==H1_CLEAN_PINS[uid],f'H1 clean-unit hash changed {uid}')
        u['heading_count']=c['standalone']; u['run_in_count']=c['run_in']

def main():
    data=BASE/'data';(data/'text').mkdir(parents=True,exist_ok=True)
    combined=[]; reports={}; whole_ledger=[]; whole_tables=[]; pending=[]
    for n,processor in [(48225,cp),(65903,pu),(66041,tp)]:
        source=load_pinned(data/'raw'/f'pg{n}.txt',SOURCES[n],BASE/'fetch.sh')
        require('[[' not in source,'Reserved structural marker in source')
        begin,end=envelope(source)
        require(begin<end,f'Envelope order pg{n}')
        sel=Selection(source,n)
        processor(sel)
        record_headings(sel)
        conservation=sel.finish()
        audit_kept(sel)
        audit_inventory(sel)
        classify_h1(sel)
        unit_meta=[]
        for u in sel.units:
            text=u.pop('clean_text')
            path=data/'text'/f'{u["unit_id"]}.txt'
            path.write_text(text+'\n',encoding='utf-8',newline='\n')
            unit_meta.append(u)
        require(len(unit_meta)=={48225:24,65903:14,66041:11}[n],f'Unit count pg{n}: {len(unit_meta)}')
        combined.extend(unit_meta)
        entries=[]
        for a,b,rec in sel.ledger:
            out={k:v for k,v in rec.items() if k not in ('first_60','start_marker','end_marker')}
            out['sha256']=sha(source[a:b]); out['source_offsets']=[a,b]
            if 'chapter' not in out:
                u=next((u for u in unit_meta if u['raw_lf_range'][0]<=rec['lf_line_range'][0]<=u['raw_lf_range'][1]),None)
                out['chapter']=u['unit_id'] if u else None
            entries.append(out)
        whole_ledger.extend(entries)
        counts=dict(sorted(Counter(r['category'] for r in entries).items()))
        reports[str(n)]=dict(source_sha256=SOURCES[n],source_lf_lines=len(sel.lines),envelope_lf=[sel.ledger.line(begin),sel.ledger.line(end)],
                              ledger_counts=counts,conservation=conservation,unit_count=len(unit_meta),units=unit_meta,headings=sel.headings,heading_inventory=sel.heading_inventory,removed_heading_inventory=sel.removed_heading_inventory,heading_counts={u["unit_id"]:u["heading_count"] for u in unit_meta},run_in_inventory=sel.run_in_inventory,run_in_counts={u["unit_id"]:u["run_in_count"] for u in unit_meta},
                              arithmetic_scan_hits=sel.arithmetic_hits,contamination_hits=sel.contamination_hits,note_reconciliation=sel.note_reconciliation)
        whole_tables.extend(sel.tables);pending.extend(sel.pending)
        print(f'pg{n}: PIN PASS envelope PASS units {len(unit_meta)} strips {len(entries)} conserved {conservation["difference"]}')
    require(len(combined)==49, f'Expected 49 units, got {len(combined)}')
    require(len(pending)==4 and all(e['status']=='ACCEPTED' for e in pending),'Accepted exception count')
    require(len(whole_tables)==22,'Table strip count')
    report=dict(schema_version=1,figure_id='carl_jung',status='AMENDED_STAGE1_H1',
                per_source=reports,strip_count=len(whole_ledger),table_strips=whole_tables,
                table_counts_per_chapter=dict(Counter(r['chapter'] for r in whole_tables)),
                pending_note_marker_exceptions=[],accepted_note_marker_exceptions=pending,units=combined,
                heading_inventory=[h for n in reports.values() for h in n['heading_inventory']],
                removed_heading_inventory=[h for n in reports.values() for h in n['removed_heading_inventory']],
                heading_inventory_scope='H1: heading on its own line(s), followed by a blank line; run-in labels are paragraph openings, not boundaries.',
                run_in_inventory=[h for n in reports.values() for h in n['run_in_inventory']],
                h1_clean_pins=H1_CLEAN_PINS,
                ferrero_opening=dict(unit_id='pu-1-intro',lf_range=[1590,1606],sha256=sha(FERRERO_OPENING),citation=FERRERO_CITATION.rstrip('\n')),
                authorised_amendments=['A1 Ferrero epigraph retained at opening of pu-1-intro','A2 bibliography entries 1–14 stripped',
                    'A3 cp-13-intro separated; PART I stripped','A4 cp-14-foreword separated; heading stripped',
                    'A5 24/14/11 units','A6 prose arithmetic, glosses, four accepted exceptions',
                    'A7 frozen heading inventory','A8 March dateline contamination','H1 standalone-only structural headings'],
                displayed_arithmetic_scan_definition='Scan LF lines of every kept unit: flag arithmetic between numeric operands with +, -, ×, ÷ or =, if isolated or indented and without running prose; two or more aligned numeric columns; consecutive numeric-only lines or numeric lines adjoining a rule; two or more underscores or long ASCII rules. Unindented arithmetic within continuous prose is retained. Independently reject retained long ruled table lines.',
                contamination=dict(definitions=CONTAMINATION,remaining_hits={}))
    json_write(data/'strip_ledger.json',whole_ledger)
    json_write(data/'strip_report.json',report)
    print(f'49 units; table strips {len(whole_tables)}; ACCEPTED marker exceptions {len(pending)}')
    print('H1 clean-unit hashes: 49/49 unchanged')
    print('Run-in counts:', {n:len(reports[str(n)]['run_in_inventory']) for n in SOURCES})
    print('Heading counts:', {n:len(reports[str(n)]['heading_inventory']) for n in SOURCES})
    for path in [BASE/'acquire.py',data/'strip_ledger.json',data/'strip_report.json']:
        print(f'SHA-256 {path}: {hashlib.sha256(path.read_bytes()).hexdigest()}')

if __name__=='__main__':main()
