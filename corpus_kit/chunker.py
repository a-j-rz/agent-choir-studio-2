"""Section chunking: the midpoint splitter, the end-of-chunk check, word statistics, serialising."""

import hashlib
import json
import re
from typing import NamedTuple

INITIALS = re.compile(r'^(?:[A-Z]\.)+$')
CANDIDATE = re.compile(r'[A-Za-z]+(?:\.[A-Za-z]+)*$')


def abbreviation_candidate(token):
    """The abbreviation a token ending in a full stop may hold: the trailing run of ASCII letters
    and internal full stops before that stop (`driver—Mr.` → `Mr`, `(Capt.` → `Capt`,
    `i.e.` → `i.e`, `“L.` → `L`). None if the token has no final stop or no such run."""
    if not token.endswith('.'):
        return None
    match = CANDIDATE.search(token[:-1])
    return match.group() if match else None


def words(text) -> int:
    """Whitespace-delimited tokens, punctuation-only tokens included."""
    return len(text.split())


def split_section(text, maximum, abbreviations=frozenset(), initials=False, protected=None) -> list:
    """Split `text` into pieces of at most `maximum` words, recursively at the boundary closest
    to half the words: a paragraph break; else a sentence boundary; else just after a semicolon
    followed by whitespace. Raises if no permitted boundary exists. Order and text are kept.

    With the defaults, every sentence boundary is permitted (Marcus's splitter). A sentence
    boundary after a token that ends in a full stop is excluded when the token's abbreviation
    candidate (`abbreviation_candidate`, so punctuation attached before it is ignored) is in
    `abbreviations`, or, with `initials=True`, when the candidate plus its stop is uppercase
    initials such as `E.` or `C.S.` (Darwin's splitter).

    With `protected` (a Protected), Locke's splitter: no split point lies in a protected zone (see
    _split_protected). With protected=None, the code below, unchanged; Protected() gives the same
    pieces.
    """
    if protected is not None:
        return _split_protected(text, maximum, abbreviations, initials, protected)
    if words(text) <= maximum:
        return [text]
    boundaries = [match.start() for match in re.finditer(r"\n\n", text)]
    if not boundaries:
        # A capital after terminal punctuation is a sentence boundary here.
        def excluded(pos):
            candidate = abbreviation_candidate(text[:pos].split()[-1])
            return candidate is not None and (
                candidate in abbreviations or
                bool(initials and INITIALS.fullmatch(candidate + '.')))
        boundaries = [match.start() for match in re.finditer(
            r'''(?<=[.!?])\s+(?=["'\[]?[A-Z])''', text) if not excluded(match.start())]
    if not boundaries:
        # Last resort: just after a semicolon followed by whitespace.
        boundaries = [match.end() for match in re.finditer(r";(?=\s)", text)]
    if not boundaries:
        raise ValueError("A sentence exceeds max_words with no semicolon; "
                         "no permitted split boundary")
    midpoint = words(text) / 2
    cut = min(boundaries, key=lambda pos: (abs(words(text[:pos]) - midpoint), pos))
    return (split_section(text[:cut].strip(), maximum, abbreviations, initials)
            + split_section(text[cut:].strip(), maximum, abbreviations, initials))


def end_check(pieces, end_abbreviations, initials):
    """An independent check on the splitter's output. `pieces` is [(chunk_id, text), ...] for
    one section; every piece but the last must not end on an abbreviation in
    `end_abbreviations` (with or without its stop) or, with `initials`, on uppercase initials.
    A last token ending in a full stop is tested by its abbreviation candidate, so punctuation
    attached before it (`driver—Mr.`, `(Capt.`) is ignored. Raises naming the chunk id and the token."""
    for chunk_id, piece in pieces[:-1]:
        last = piece.split()[-1]
        if last.endswith('.'):
            candidate = abbreviation_candidate(last)
            hit = candidate is not None and (
                candidate in end_abbreviations or
                bool(initials and INITIALS.fullmatch(candidate + '.')))
        else:
            hit = last.removesuffix('.') in end_abbreviations or bool(initials and INITIALS.fullmatch(last))
        if hit:
            raise ValueError(f'Abbreviation at chunk end: {chunk_id}: {last}')


def word_stats(chunks) -> dict:
    """{min, median, p90, max} of the chunks' word_count; p90 by nearest rank."""
    sizes = sorted(c['word_count'] for c in chunks)
    n = len(sizes)
    return {'min': sizes[0], 'median': (sizes[(n - 1) // 2] + sizes[n // 2]) / 2,
            'p90': sizes[(9 * n + 9) // 10 - 1], 'max': sizes[-1]}


def serialise(chunks) -> tuple[str, str]:
    """(payload, sha256): one JSON object per line, ensure_ascii off; the SHA-256 of its UTF-8."""
    payload = ''.join(json.dumps(c, ensure_ascii=False) + '\n' for c in chunks)
    return payload, hashlib.sha256(payload.encode('utf-8')).hexdigest()


# --- Protected zones (lifted from Locke's chunk.py, pair 3) ---------------------------------------

class Protected(NamedTuple):
    """What split_section(protected=...) must never cut, and title_check verifies afterwards."""
    lines: frozenset = frozenset()   # run-in titles, bare section numbers, joined subheads: whole lines
    marker: re.Pattern | None = None # a section marker such as Locke's `Sect. n.`, matched at a line start
    shorts: frozenset = frozenset()  # short paragraphs kept as printed, found by their text anywhere


# No split point, sentence or semicolon, lies inside a protected zone:
# - a protected line (one of `lines` that is a whole line), through the line break that ends it;
# - a marker at a line start through the end of its section's first sentence; a first sentence longer
#   than `maximum` may split only at its own semicolons;
# - and no split point, paragraph break included, falls at the end of, or inside, a short paragraph,
#   found by its text wherever it sits.
# Off only in mutation proofs.
TITLE_EXCLUSION = True
MARKER_EXCLUSION = True
LONG_FIRST_SEMICOLONS = True
SHORT_EXCLUSION = True
SENTENCE = re.compile(r'''(?<=[.!?])\s+(?=["'\[]?[A-Z])''')


def _abbreviation_boundary(text, pos, abbreviations, initials):
    """The kit's exclusion: the boundary follows a listed abbreviation or uppercase initials."""
    candidate = abbreviation_candidate(text[:pos].split()[-1])
    return candidate is not None and (candidate in abbreviations or
                                      bool(initials and INITIALS.fullmatch(candidate + '.')))


def _first_sentence_end(text, m, abbreviations, initials):
    """The end of the first sentence after a marker match m (after the marker's own stop)."""
    return next((b.start() for b in SENTENCE.finditer(text, m.end()) if b.start() > m.end()
                 and not _abbreviation_boundary(text, b.start(), abbreviations, initials)), len(text))


def _protected_zone(text, pos, protected, abbreviations, initials, maximum, semicolon=False):
    """Whether offset pos lies in a protected line zone of its line, or in a marker zone of its paragraph.

    A marker zone runs from a marker matched at a line start through the end of that section's first
    sentence, across single line breaks, never past the paragraph's end. Where that first sentence is
    longer than `maximum` words, its own semicolons (after the marker) are split points."""
    start = text.rfind('\n', 0, pos) + 1
    line_end = text.find('\n', pos)
    if TITLE_EXCLUSION and line_end >= 0 and text[start:line_end] in protected.lines:
        return True
    if protected.marker is None or not MARKER_EXCLUSION:
        return False
    q = text.rfind('\n\n', 0, pos)
    zone_from = 0 if q < 0 else q + 2  # the paragraph's start: every line start from here to pos
    paragraph_end = text.find('\n\n', pos)
    paragraph_end = len(text) if paragraph_end < 0 else paragraph_end
    line_start = zone_from
    while 0 <= line_start <= pos:
        m = protected.marker.match(text, line_start)
        if m is not None:
            zone_end = min(_first_sentence_end(text, m, abbreviations, initials), paragraph_end)
            if semicolon and LONG_FIRST_SEMICOLONS and words(text[line_start:zone_end]) > maximum:
                if pos <= m.end():  # a first sentence over maximum: its own semicolons are split points
                    return True
            elif pos < zone_end:
                return True
        nl = text.find('\n', line_start, pos)
        line_start = nl + 1 if nl >= 0 else -1
    return False


def _short_zones(text, shorts):
    """[(a, b)]: every occurrence of each short paragraph's text in text, found by its text."""
    zones = []
    for q in sorted(shorts):
        a = text.find(q)
        while a >= 0:
            zones.append((a, a + len(q)))
            a = text.find(q, a + 1)
    return zones


def _in_short(text, pos, shorts):
    """Whether offset pos lies inside, or at the end of, a short paragraph. Just before one is allowed."""
    if not (SHORT_EXCLUSION and shorts):
        return False
    return any(a < pos <= b for a, b in _short_zones(text, shorts))


def _split_protected(text, maximum, abbreviations, initials, protected):
    """split_section's protected path: Locke's split_titled, step for step. With Protected() it
    gives split_section's pieces. The fallbacks are the kit's: a sentence boundary, then a semicolon."""
    if words(text) <= maximum:
        return [text]
    shorts = protected.shorts
    boundaries = [match.start() for match in re.finditer(r"\n\n", text)
                  if not _in_short(text, match.start(), shorts)]
    if not boundaries:
        boundaries = [match.start() for match in SENTENCE.finditer(text)
                      if not _abbreviation_boundary(text, match.start(), abbreviations, initials)
                      and not _protected_zone(text, match.start(), protected, abbreviations, initials, maximum)
                      and not _in_short(text, match.start(), shorts)]
    if not boundaries:
        boundaries = [match.end() for match in re.finditer(r";(?=\s)", text)
                      if not _protected_zone(text, match.end(), protected, abbreviations, initials, maximum, True)
                      and not _in_short(text, match.end(), shorts)]
    if not boundaries:
        raise ValueError("A sentence exceeds max_words with no semicolon; "
                         f"no permitted split boundary: {text[:40]!r}")
    midpoint = words(text) / 2
    cut = min(boundaries, key=lambda pos: (abs(words(text[:pos]) - midpoint), pos))
    return (_split_protected(text[:cut].strip(), maximum, abbreviations, initials, protected)
            + _split_protected(text[cut:].strip(), maximum, abbreviations, initials, protected))


def title_check(unit_id, text, pieces, protected, maximum, abbreviations=frozenset(), initials=False):
    """The independent check after chunking one unit with `protected`. It recomputes every zone with
    its own code and calls neither the splitter nor any helper the splitter uses, so a fault there
    cannot blind it. Raises ValueError naming `unit_id` and the chunk number (1-based; 0 for the unit);
    returns nothing.

    1. Each `lines` entry occurs exactly once as a whole line opening its paragraph, its body on the
       next line; each `shorts` entry occurs exactly once in `text` (counted by regex lookahead).
    2. The pieces reproduce the unit: each starts at the running offset, separated only by whitespace,
       and the last ends at len(text).
    3. No piece ends inside, or at the end of, a short zone.
    4. No piece's last line is a `lines` entry or the leading words of one, both compared with
       whitespace normalised.
    5. With a marker: a marker zone runs from a marker at the start of any line of a paragraph
       through the end of that section's first sentence, across single line breaks, never past the
       paragraph's end. No piece ends on a bare marker or inside a zone, except, where that first
       sentence is longer than `maximum` words, at one of its own semicolons.
    """
    def fail(k, what):
        raise ValueError(f'{unit_id}: chunk {k}: {what}')

    # 1. Found exactly once, by this function's own search.
    for entry in sorted(protected.lines):
        k = len(re.findall(r'(?:^|\n\n)' + re.escape(entry) + r'\n(?!\n)', text))
        if k != 1:
            fail(0, f'protected line found {k} times opening a paragraph, not once: {entry!r}')
    zones = []
    for entry in sorted(protected.shorts):
        at = [m.start() for m in re.finditer('(?=' + re.escape(entry) + ')', text)]
        if len(at) != 1:
            fail(0, f'short paragraph found {len(at)} times, not once: {entry!r}')
        zones.append((at[0], at[0] + len(entry)))

    # 2. The pieces reproduce the unit.
    ends, gaps, offset = [], [], 0
    for i, piece in enumerate(pieces, 1):
        if not text.startswith(piece, offset):
            fail(i, 'does not start at the running offset')
        end = offset + len(piece)
        ends.append(end)
        if i < len(pieces):
            gap = re.match(r'\s+', text[end:])
            if gap is None:
                fail(i, 'not separated from the next piece by whitespace')
            gaps.append(gap[0])
            offset = end + len(gap[0])
    if not pieces or ends[-1] != len(text):
        fail(len(pieces), 'the pieces do not reach the end of the unit')

    # 3. No piece ends inside or at the end of a short zone.
    for i, end in enumerate(ends, 1):
        for a, b in zones:
            if a < end <= b:
                fail(i, f'ends inside or at the end of a short paragraph: {text[a:b]!r}')

    # 4. No piece ends on a protected line or its leading words, both compared with whitespace
    # normalised (' '.join(x.split())), so an entry printed with irregular spacing is still found.
    leading = {' '.join(e.split()[:k]) for e in protected.lines for k in range(1, len(e.split()) + 1)}
    for i, piece in enumerate(pieces, 1):
        last_line = ' '.join(piece.rsplit('\n', 1)[-1].split())
        if last_line in leading:
            fail(i, f'ends on a protected line: {last_line!r}')

    # 5. Markers.
    if protected.marker is None:
        return
    boundary = re.compile(r'([.!?])(\s+)(?=["\'\[]?[A-Z])')
    letters = re.compile(r'[A-Za-z]+(?:\.[A-Za-z]+)*$')
    capitals = re.compile(r'(?:[A-Z]\.)+')
    for i, piece in enumerate(pieces, 1):
        # Every marker zone of the paragraph the piece ends in: from a marker at the start of any of
        # its lines, through that section's first sentence, across single line breaks, never past the
        # paragraph's end. No piece ends inside one, except at a permitted semicolon.
        end = ends[i - 1]
        q = text.rfind('\n\n', 0, end)
        paragraph_start = 0 if q < 0 else q + 2
        stop = text.find('\n\n', end)
        paragraph_end = len(text) if stop < 0 else stop
        line_starts = [paragraph_start] + [paragraph_start + k + 1
                                           for k, c in enumerate(text[paragraph_start:end]) if c == '\n']
        for start in line_starts:
            m = protected.marker.match(text, start)
            if m is None:
                continue
            if end <= m.end() or not text[m.end():end].strip():
                fail(i, f'ends on a bare marker: {text[start:end]!r}')
            first_end = paragraph_end
            for b in boundary.finditer(text, start, paragraph_end):
                pos = b.start(2)
                if pos <= m.end():
                    continue
                token = text[start:pos].split()[-1]
                run = letters.search(token[:-1]) if token.endswith('.') else None
                if run is not None and (run.group() in abbreviations or
                                        (initials and capitals.fullmatch(run.group() + '.'))):
                    continue
                first_end = pos
                break
            long_first = len(text[start:first_end].split()) > maximum
            if end < first_end and not (long_first and piece.endswith(';')):
                fail(i, f'cut inside the first sentence after its marker: {text[start:end][:60]!r}')
