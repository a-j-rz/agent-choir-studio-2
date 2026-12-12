"""Locating and recording spans of a source: unique markers, balanced brackets, the ledger."""

import bisect
import re


def nc(text) -> int:
    """The number of non-whitespace characters (spaces, tabs and newlines are not counted)."""
    return sum(not c.isspace() for c in text)


def unique(s, marker, lo=0, hi=None) -> int:
    """The offset of `marker` in s[lo:hi]; raises unless it occurs there exactly once."""
    hi = len(s) if hi is None else hi
    p = s.find(marker, lo, hi)
    if p < 0 or s.find(marker, p + len(marker), hi) >= 0:
        raise ValueError(f'Marker not unique in region: {marker!r}')
    return p


def balanced(s, start, left, right, limit) -> int:
    """The offset just after the `right` that closes the `left` at `start`, counting nesting,
    searching no further than `limit`; raises if it does not close before `limit`."""
    depth = 0
    for i in range(start, limit):
        if s[i] == left:
            depth += 1
        elif s[i] == right:
            depth -= 1
            if depth == 0:
                return i + 1
    raise ValueError(f'Unbalanced {left} at offset {start}')


class Ledger:
    """Every categorised span stripped from one source, with the record the strip report keeps.

    Guarantees: an empty span is rejected; entries iterate as (start, end, record) in insertion
    order until check_overlap() sorts them by start (stable); check_overlap() raises on the
    first overlap. Rendering and heading rules stay in the recipe.
    """

    def __init__(self, s):
        self.s = s
        self._newlines = [-1] + [m.start() for m in re.finditer('\n', s)]
        self.entries = []

    def line(self, p) -> int:
        """The 1-based LF line of offset p."""
        return bisect.bisect_left(self._newlines, p)

    def add(self, a, b, category):
        if a >= b:
            raise ValueError(f'Empty span: {category}')
        t = self.s[a:b]
        self.entries.append((a, b, {'category': category, 'start_marker': t[:60],
                                    'end_marker': t[-60:],
                                    'lf_line_range': [self.line(a), self.line(b - 1)],
                                    'token_count': len(t.split()),
                                    'non_whitespace_chars': nc(t), 'first_60': t[:60]}))

    def __iter__(self):
        return iter(self.entries)

    def check_overlap(self):
        """Sort the entries by start (stable) and raise on the first pair that overlaps."""
        self.entries.sort(key=lambda v: v[0])
        for prev, cur in zip(self.entries, self.entries[1:]):
            if prev[1] > cur[0]:
                raise ValueError(f'Overlapping ledger {prev[2]} / {cur[2]}')


def contamination(text, terms) -> list:
    """The terms that occur in `text`, in the order given."""
    return [x for x in terms if x in text]


# --- Guards lifted from pair 3 (Descartes, Locke): G1 leak, G2 site exactness, the join rule and
# its guard, the numeric-paragraph guard. Each raises on failure; a recipe calls them after assembly.

SHINGLE = 8
NORMALISE = re.compile(r'[^\w\s]|_')
WORD = re.compile(r'\w')
NUMERIC_MARKS = frozenset({'£', 's.', 'd.', 'l.', '½', '¼', '¾', '⅓', '⅔', '⅛', '⅜', '⅝', '⅞',
                           'qr.', 'qrs.', 'oz.', 'dwt.', 'gr.', 'lb.', 'lbs.', 'cwt.', 'p.', 'pag.', 'Pag.',
                           'fol.'})


def _lf_line(s, p) -> int:
    """The 1-based LF line of offset p (as Ledger.line)."""
    return s.count('\n', 0, p) + 1


def _flat(t) -> str:
    return ' '.join(t.split())


def _compact(t) -> str:
    return ''.join(c for c in t if not c.isspace())


def shingles(text, n=SHINGLE) -> set:
    """Every run of `n` consecutive words of `text`, joined by single spaces.

    Guarantees: lower-cased; every character matching `[^\\w\\s]|_` removed first (punctuation and
    underscores; letters of any script and digits survive), so italic underscores, punctuation and
    re-wrapping cannot hide a shared run; split on whitespace. Fewer than `n` words give no shingle.
    """
    w = NORMALISE.sub('', text.lower()).split()
    return {' '.join(w[i:i + n]) for i in range(len(w) - n + 1)}


def leak_guard(s, units, regions, bodies, n=SHINGLE, raise_on_leak=True) -> dict:
    """G1: no `n`-word shingle of text that is not the author's survives in the kept text, unless it
    also occurs in the author's own raw text.

    `units`: [(start, end)], the raw ranges in `s` of the author's units. `regions`: [(start, end,
    kind)], every region of `s` whose text is not the author's, the envelope included. The recipe
    must find each region from its own landmarks or shapes, never from the ledger: the kit cannot
    see where a region came from, and a region read back from the ledger can only confirm the strip.
    `bodies`: each unit's kept text as written to the clean file, without unit markers.

    Guarantees: "own" text is each unit's raw range minus the union of every region, taken as the
    separate pieces between regions, with shingles taken per piece, so no shingle spans a removed
    region and no region vouches for itself. For each region, a leak is a shingle in the region and
    the kept text but not in own text; one in all three is set aside. Raises ValueError naming the
    count and the first three leaks as (kind, LF line, shingle) when any leak exists, unless
    `raise_on_leak` is False (the selftest only). Returns {'regions': {kind: count}, 'shingles':
    total region shingles, 'set_aside': count, 'leaks': [(kind, LF line, shingle)]}.
    """
    cuts = sorted((x, y) for x, y, _ in regions)
    own = set()
    for a, b in units:
        cursor = a
        for x, y in cuts:
            if y <= cursor or x >= b:
                continue
            own |= shingles(s[cursor:max(cursor, x)], n)
            cursor = max(cursor, y)
        own |= shingles(s[cursor:max(cursor, b)], n)
    kept = set().union(*(shingles(t, n) for t in bodies))
    leaks, aside, total, kinds = [], set(), 0, {}
    for x, y, kind in sorted(regions):
        found = shingles(s[x:y], n)
        total += len(found)
        kinds[kind] = kinds.get(kind, 0) + 1
        aside |= found & kept & own
        leaks += [(kind, _lf_line(s, x), k) for k in sorted(found & kept - own)]
    if leaks and raise_on_leak:
        raise ValueError(f'Text not the author\'s leaks into the kept text ({len(leaks)} shingles), '
                         f'e.g. {leaks[:3]}')
    return {'regions': kinds, 'shingles': total, 'set_aside': len(aside), 'leaks': leaks}


def site_exact(s, ledger, regions, clean, shapes=None, side_words=3, skip=('envelope',)) -> dict:
    """G2: every strip is exactly its region, and the raw words beside it survive adjacent.

    `ledger`: a Ledger or its entries [(start, end, record)]. `regions`: [(start, end, kind)] as for
    leak_guard, found by the recipe, kinds named as the ledger's categories. `clean`: the author's
    kept text of the whole file, joined without unit markers. `shapes`: {category: compiled regex}
    for categories that are marks.

    Guarantees, for every category in the ledger but `skip`, strips and regions each sorted by start:
    the number of strips equals the number of regions of that kind (raises at once otherwise); each
    strip's (start, end) equals its region's; where the category has a shape, the shape fullmatches
    the strip's text; and the raw words on each side survive adjacent: up to `side_words` whitespace
    tokens ending at the region's start and up to `side_words` beginning at the region's end, from raw
    text outside every other strip (this strip's own overreach counts as raw text, so a strip that eats
    a neighbour is caught here as well as by equality), whitespace removed and concatenated, must occur
    in `clean` with its whitespace removed. The words come from the region's own ends, never from a
    ledger span's end. Raises ValueError naming, for every failing site, the category, the LF line
    and what failed (the words, for a side-word failure). Returns {category: sites checked}.
    """
    entries = sorted(((x, y, r['category']) for x, y, r in ledger), key=lambda e: e[0])
    shapes = shapes or {}
    flat_clean = _compact(clean)
    failures, counts = [], {}
    for cat in dict.fromkeys(c for _, _, c in entries if c not in skip):
        mine = [(x, y) for x, y, c in entries if c == cat]
        own = sorted((x, y) for x, y, k in regions if k == cat)
        if len(mine) != len(own):
            raise ValueError(f'{cat}: {len(mine)} strips, {len(own)} regions')
        for (lx, ly), (ox, oy) in zip(mine, own):
            line = _lf_line(s, ox)
            if (lx, ly) != (ox, oy):
                failures.append(f'{cat} at LF {line}: strip {s[lx:ly]!r} is not exactly its region {s[ox:oy]!r}')
            if cat in shapes and shapes[cat].fullmatch(s[lx:ly]) is None:
                failures.append(f'{cat} at LF {line}: strip {s[lx:ly]!r} does not match its shape')
            # Raw text outside every other strip, as (start, end).
            outside, cursor = [], 0
            for x, y, _ in entries:
                if (x, y) == (lx, ly):
                    continue
                if x > cursor:
                    outside.append((cursor, x))
                cursor = max(cursor, y)
            outside.append((cursor, len(s)))
            lw, rw = [], []
            for a, b in reversed([(a, min(b, ox)) for a, b in outside if a < ox]):
                lw = s[a:b].split() + lw
                if len(lw) >= side_words:
                    break
            for a, b in [(max(a, oy), b) for a, b in outside if b > oy]:
                rw += s[a:b].split()
                if len(rw) >= side_words:
                    break
            lw, rw = lw[-side_words:] if side_words else [], rw[:side_words]
            if _compact(''.join(lw)) + _compact(''.join(rw)) not in flat_clean:
                failures.append(f'{cat} at LF {line}: the words beside it did not survive adjacent '
                                f'({" ".join(lw)!r} | {" ".join(rw)!r})')
            counts[cat] = counts.get(cat, 0) + 1
    if failures:
        raise ValueError(f'Strip sites not exact ({len(failures)}): ' + '; '.join(failures))
    return counts


def complement(s, ledger, a, b, join_space=True) -> tuple:
    """The kept text of s[a:b]: every ledger strip removed, nothing else changed but the join rule.

    `ledger`: a Ledger or its entries. Guarantees: a strip crossing `a` or `b` raises; the join rule:
    where a word character (\\w) would meet a word character across a strip site, exactly one space
    is inserted, and nothing is added anywhere else. Returns (text, seams, joins): seams are
    (offset in text, raw offset) wherever a strip was removed between kept text; joins are
    {lf_line, categories, context} wherever a space went in. Before returning it runs join_guard on
    its own output, as Descartes's complement did; join_guard is separate code and can be run alone.
    """
    entries = sorted(((x, y, r['category']) for x, y, r in ledger), key=lambda e: e[0])
    pieces, cursor = [], a
    for x, y, cat in entries:
        if x >= b or y <= a:
            continue
        if not (a <= x < y <= b):
            raise ValueError(f'Strip crosses the range boundary at LF {_lf_line(s, x)}')
        pieces += [(s[cursor:x], cursor), cat]
        cursor = y
    pieces.append((s[cursor:b], cursor))
    out, seams, joins, site = '', [], [], []
    for piece in pieces:
        if isinstance(piece, str):
            site.append(piece)
            continue
        text, at = piece
        if not text:
            continue
        if out and site:
            if join_space and WORD.match(out[-1]) and WORD.match(text[0]):
                joins.append({'lf_line': _lf_line(s, at), 'categories': site,
                              'context': _flat(out[-30:]) + ' ' + _flat(text[:30])})
                out += ' '
            seams.append((len(out), at))
        out += text
        site = []
    join_guard(out, seams, s)
    return out, seams, joins


def join_guard(text, seams, s=None):
    """The guard on the join rule, separate from it: raises if any seam has a word character on both
    sides, naming the raw offset (and its LF line when the source `s` is given) and the context.
    `seams` are (offset in text, raw offset), as complement returns them. Returns nothing."""
    for p, at in seams:
        if 0 < p < len(text) and WORD.match(text[p - 1]) and WORD.match(text[p]):
            where = f'LF {_lf_line(s, at)}' if s is not None else f'raw offset {at}'
            raise ValueError(f'Word join at strip site {where}: {_flat(text[max(0, p - 30):p + 30])!r}')


def numeric_guard(paragraphs, kept=(), min_tokens=3, share=0.6, marks=NUMERIC_MARKS) -> list:
    """Smith's guard (O59): a kept paragraph that is mostly numbers is a table or list a strip missed.

    `paragraphs`: [(unit_id, lf_line, paragraph)]. A paragraph is numeric when it has at least
    `min_tokens` whitespace tokens and at least `share` of them contain a digit or are in `marks`.
    `kept`: [(unit_id, flattened paragraph, reason)], numeric paragraphs kept on purpose.
    Guarantees: raises naming each numeric paragraph not in `kept` (by unit and flattened text);
    raises naming each `kept` entry whose unit is among `paragraphs`' units but which matches no
    numeric paragraph (stale). Returns the numeric paragraphs found, as given.
    """
    numeric = []
    for uid, line, p in paragraphs:
        tokens = p.split()
        hits = sum(1 for k in tokens if any(c.isdigit() for c in k) or k in marks)
        if len(tokens) >= min_tokens and hits >= share * len(tokens):
            numeric.append((uid, line, p))
    listed = {(uid, para) for uid, para, _ in kept}
    unlisted = [(uid, line, p) for uid, line, p in numeric if (uid, _flat(p)) not in listed]
    if unlisted:
        raise ValueError('Numeric paragraph(s) kept: ' + '; '.join(
            f'{uid} LF {line}: {_flat(p)[:80]!r}' for uid, line, p in unlisted))
    units = {uid for uid, _, _ in paragraphs}
    stale = sorted({(uid, para) for uid, para in listed if uid in units}
                   - {(uid, _flat(p)) for uid, _, p in numeric})
    if stale:
        raise ValueError(f'Numeric kept entries that match no numeric paragraph: {stale}')
    return numeric
