"""Facts that came from nowhere (V2.1): the numbers and names in a new text that no source holds. Pure, no model.

    invented(text, sources, old)  → [{"kind": "number" | "name", "start", "end", "text"}], in the text's order
    gaps(text, old)               → [(start, end)] of each gap left for the author: [bracketed words], with or without
                                    a question mark, that the old piece doesn't have

A number is compared by its value, so "forty" and "40" are one, as are "third" and "3". Its unit isn't compared.
A name is a capitalised word that isn't only starting a sentence, compared with its capitals: the "Mill" of a
person isn't the "mill" of a village. Only the months and the days of the week are compared without them: a typed
"october" is a source for "October". The words of a gap that ends in a question mark are not checked; those of one
that doesn't are, since it may state a fact. A place in a text is in code points.
It can flag what is fine, and can miss a name that only ever starts a sentence: it marks what to look at.
"""

from fractions import Fraction
import re
from typing import Any, Iterable
import unicodedata

BRACKETS = re.compile(r"\[[^\[\]]*[\w?][^\[\]]*\]")
ASKS = re.compile(r"\?\s*\]$")

UNITS = {w: n for n, w in enumerate("one two three four five six seven eight nine".split(), 1)}
TEENS = {w: n for n, w in enumerate("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
                                    "nineteen".split(), 10)}
TENS = {w: n * 10 for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SCALES = {"thousand": 10**3, "million": 10**6, "billion": 10**9}
ORDINALS = {**{w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh "
                                          "twelfth thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth "
                                          "nineteenth".split(), 1)},
            **{w[:-1] + "ieth": n for w, n in TENS.items()}}
OTHERS = {"zero": 0, "half": Fraction(1, 2), "dozen": 12, "dozens": 12, "twice": 2, "thrice": 3,
          "hundreds": 100, "thousands": 10**3, "millions": 10**6, "billions": 10**9, "hundredth": 100, "thousandth": 1000}
AFTER_DIGITS = {**SCALES, "hundred": 100, "dozen": 12}
NO_NUMBER_AFTER = {"no", "any", "some", "every", "each", "this", "that", "the", "which"}  # "no one", "this one"

TOKEN = re.compile(r"\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?|[^\W\d_]+")
WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
JOINED = re.compile(r"\s+|\s?[-‐‑]\s?")

# Capitalised for a sentence or a title, never a name.
PLAIN = set("""a an the i we you he she it they me us him her them my our your his its their this that these those
    who whom whose which what when where why how if as at by for from in into of off on onto out over to up with
    without under after before between during through until while and but or nor so yet not no yes all any both each
    every few many more most other some such one there here then than also only is are was were be been being am do
    does did has have had will would shall should can could may might must let please mr mrs ms dr prof rev sr jr""".split())
CALENDAR = set("""january february march april may june july august september october november december
    monday tuesday wednesday thursday friday saturday sunday""".split())  # compared without their capitals
STARTS = re.compile(r"(?:(?:^|\n|\|)\s*(?:[-–—•▪◦*]|\d+[.)])?|[.!?…][\"”’')\]]*\s)\s*[\"“‘'(\[]*$")
SHORTENED = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|St|Prof|Rev|Sr|Jr)|(?:^|[\s.(])[^\W\d_])\.\s+$")


def gaps(text: str, old: str = "") -> list[tuple[int, int]]:
    """Brackets that the old piece has too are ordinary text, however their spaces fall."""
    had = {" ".join(m[0].split()) for m in BRACKETS.finditer(old)}
    return [m.span() for m in BRACKETS.finditer(text) if " ".join(m[0].split()) not in had]


def _without_questions(text: str, old: str) -> str:
    """Without the words of each gap that asks. The same length, so that a place in it is a place in the text."""
    for start, end in gaps(text, old):
        if ASKS.search(text[start:end]):
            text = text[:start] + "x" * (end - start) + text[end:]
    return text


# ---------------------------------------------------------------- numbers

def numbers(text: str) -> list[tuple[int, int, Fraction]]:
    """(start, end, value) of each number, in digits or words."""
    tokens = [(m.start(), m.end(), m[0].lower()) for m in TOKEN.finditer(text)]
    out, i = [], 0
    while i < len(tokens):
        found, i_next = _digits(text, tokens, i) if tokens[i][2][0].isdigit() else _words(text, tokens, i)
        if found is not None:
            out.append((tokens[i][0], tokens[i_next - 1][1], found))
        i = max(i_next, i + 1)
    return out


def _joined(text, tokens, i) -> bool:
    """Whether token i follows the one before it with only a space or a hyphen between, as one number's words do."""
    return 0 < i < len(tokens) and bool(JOINED.fullmatch(text[tokens[i - 1][1]:tokens[i][0]]))


def _digits(text, tokens, i) -> tuple[Fraction | None, int]:
    start, end, digits = tokens[i]
    value = Fraction(digits.replace(",", ""))
    if i + 1 < len(tokens):
        word, touching = tokens[i + 1][2], tokens[i + 1][0] == end
        money = text[:start].rstrip()[-1:] in tuple("£$€")
        by = {"k": 10**3, "bn": 10**9, **({"m": 10**6} if money else {})}.get(word) if touching else None
        by = by or (AFTER_DIGITS.get(word) if _joined(text, tokens, i + 1) else None)
        if by:
            return value * by, i + 2
    return value, i + 1


def _words(text, tokens, i) -> tuple[Fraction | None, int]:
    """One number in words from token i: "two hundred and six", "twenty-fifth". (None, …) where none begins there."""
    word = tokens[i][2]
    if len(word) == 1 and unicodedata.category(word) == "No":  # ½
        return Fraction(unicodedata.numeric(word)).limit_denominator(1000), i + 1
    after = text[tokens[i][1]:]
    if word in ("first", "second") and after.startswith(","):  # "First, …" counts nothing
        return None, i + 1
    if word == "one" and (after.startswith(("'s", "’s", " another")) or (
            _joined(text, tokens, i) and tokens[i - 1][2] in NO_NUMBER_AFTER)):
        return None, i + 1
    if word in OTHERS:
        return Fraction(OTHERS[word]), i + 1
    total = now = 0
    last, j = None, i  # last: what the word before was; units and teens end a number unless a scale follows
    while j < len(tokens) and (j == i or _joined(text, tokens, j)):
        w = tokens[j][2]
        if w in ORDINALS and (last in (None, "hundred", "scale", "and") or last == "tens" and ORDINALS[w] < 10):
            return Fraction(total + now + ORDINALS[w]), j + 1
        if w in UNITS and last in (None, "tens", "hundred", "scale", "and"):
            now, last = now + UNITS[w], "units"
        elif w in TEENS and last in (None, "hundred", "scale", "and"):
            now, last = now + TEENS[w], "teens"
        elif w in TENS and last in (None, "hundred", "scale", "and"):
            now, last = now + TENS[w], "tens"
        elif w == "hundred" and last in (None, "units", "teens", "tens"):
            now, last = (now or 1) * 100, "hundred"
        elif w in SCALES and last not in ("scale", "and"):
            total, now, last = total + (now or 1) * SCALES[w], 0, "scale"
        elif w == "and" and last in ("hundred", "scale") and _begins(tokens, j + 1):
            last = "and"
        else:
            break
        j += 1
    return (None, i + 1) if last is None else (Fraction(total + now), j)


def _begins(tokens, j) -> bool:
    return j < len(tokens) and any(tokens[j][2] in some for some in (UNITS, TEENS, TENS, ORDINALS))


# ---------------------------------------------------------------- names

def _bare(word: str) -> str:
    return re.sub(r"['’](?:s|S)$", "", word)


def _starts(text: str, at: int) -> bool:
    before = text[:at]
    return bool(STARTS.search(before)) and not SHORTENED.search(before)


def names(text: str) -> list[tuple[int, int, str]]:
    """(start, end, word) of each capitalised word that isn't only starting a sentence."""
    words = [(m.start(), m.start() + len(_bare(m[0])), _bare(m[0])) for m in WORD.finditer(text)]
    capital = [(a, b, w) for a, b, w in words if w[0].isupper() and len(w) > 1
               and re.split("['’]", w)[0].lower() not in PLAIN]  # We'll, I’m
    named = {w for a, _, w in capital if any(c.isupper() for c in w[1:]) or not _starts(text, a)}
    named |= {w for _, _, w in words if not w[0].isupper() and any(c.isupper() for c in w)}  # iPhone
    return [(a, b, w) for a, b, w in words if w in named]


# ---------------------------------------------------------------- what no source holds

def invented(text: str, sources: Iterable[str], old: str = "") -> list[dict[str, Any]]:
    held = "\n.\n".join(sources)  # a full stop between, so no number runs on from one source to the next
    values, known = {v for _, _, v in numbers(held)}, {_bare(m[0]) for m in WORD.finditer(held)}
    dated = CALENDAR & {w.lower() for w in known}
    checked = _without_questions(text, old)
    out = [{"kind": "number", "start": a, "end": b, "text": text[a:b]} for a, b, v in numbers(checked)
           if v not in values]
    for a, b, w in names(checked):
        if w in known or w.upper() in known or w.lower() in dated:
            continue
        if out and out[-1]["kind"] == "name" and text[out[-1]["end"]:a] == " ":  # a name of two words is one
            out[-1].update(end=b, text=text[out[-1]["start"]:b])
        else:
            out.append({"kind": "name", "start": a, "end": b, "text": text[a:b]})
    return sorted(out, key=lambda f: f["start"])
