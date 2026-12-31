"""The pictures in a document, as its reader sees them (V2.1; Decisions S21). By code alone: no model, nothing kept.

    find(data)        every picture the reader (document.read) counts as not read, in order, each with its id: S10.p1
    clean(picture)    the PNG to send: cropped as the page shows it, upright, and nothing in it but the picture
    small(picture)    the same as a small JPEG, for the asker's own page
    different(found)  one entry for each different picture, with every place it stands in
    unread(left)      the sentence for the ones nobody described, with why, and the parts they are in

What Office cropped away is still in the file; so may be where and when a photograph was taken, and by whom. None of
that is sent. The crop is cut first, on the picture as it is stored, always inwards, and what is left is copied pixel by
pixel into a new image, which is all that is encoded. Office's alternative text is not used: Office often writes it by
itself, so it isn't surely the author's.
"""

import hashlib
import io
import logging
import math
from typing import Any, NamedTuple
import warnings

from lxml import etree
from PIL import Image, ImageOps, ImageStat

from document.read import OFF, at, q, qs, walked

logging.getLogger("PIL").setLevel(logging.INFO)  # at DEBUG it logs what a photograph carries: where, when, by whom

FORMATS = ("PNG", "JPEG", "WEBP", "GIF", "BMP", "TIFF")
MAX_SIDE = 2_400  # of what is sent, in pixels
MAX_PIXELS = 50_000_000  # of what is stored: a small file can unpack to a huge picture
SMALL_SIDE = 480
CLUTTER_PARTS, CLUTTER_PIXELS = 3, 48
ORIENTATION = 0x0112

# Why a picture wasn't described, each after a number.
WHY = {
    "format": "in a format that can't be read; replace it with a PNG if it matters",
    "behind": "on the layout or background",
    "hidden": "hidden, so not on the page",
    "outside": "kept outside the file",
    "huge": "too large to open safely; make it smaller if it matters",
    "damaged": "damaged; put it in again if it matters",
    "clutter": "probably a logo or decoration",
    "left_out": "left out by the asker",
    "too_many": "over the most that are described at once",
    "failed": "tried, and not described",
}


class Unreadable(ValueError):
    """This picture can't be sent: one of WHY."""


class Picture(NamedTuple):
    id: str  # empty for one behind the page: it is on several, and has no place of its own
    parts: tuple[str, ...]
    count: int  # one, but for those behind the page
    why: str  # one of WHY, or empty: it can be described
    stored: bytes = b""
    crop: tuple[float, float, float, float] = (0, 0, 1, 1)  # left, top, right, bottom of what is shown, of the stored one
    width: int = 0  # as it would be sent
    height: int = 0
    clutter: bool = False

    @property
    def key(self) -> str:
        """Which picture it is: what is stored, and what of it is shown."""
        return hashlib.sha256(hashlib.sha256(self.stored).digest() + repr(self.crop).encode()).hexdigest()


# ---------------------------------------------------------------- finding them

def find(data: bytes) -> list[Picture]:
    """Raises document.read.DocumentRefused, as the reader does."""
    _, walker = walked(data)
    out, met = [], {}
    for parts, count, node, source, seen in walker.pictures:
        if node is None:
            out.append(Picture("", parts, count, "behind"))
            continue
        met[parts[0]] = met.get(parts[0], 0) + 1
        id = f"{parts[0]}.p{met[parts[0]]}"
        try:
            if not seen or _hidden(node):
                raise Unreadable("hidden")
            stored, crop = _stored(node, source), _shown(node)
            width, height = _size(stored, crop)
            out.append(Picture(id, parts, 1, "", stored, crop, width, height, min(width, height) < CLUTTER_PIXELS))
        except Unreadable as why:
            out.append(Picture(id, parts, 1, str(why)))
    order = {p.id: n for n, p in enumerate(walker.parts)}
    out.sort(key=lambda p: order.get(p.parts[0], 0) if p.id else len(order))  # a stable sort: their order in a part stays
    where: dict[str, set[str]] = {}
    for p in out:
        if not p.why:
            where.setdefault(p.key, set()).add(p.parts[0])
    return [p._replace(clutter=True) if not p.why and len(where[p.key]) >= CLUTTER_PARTS else p for p in out]


def different(found: list[Picture]) -> list[tuple[Picture, tuple[str, ...]]]:
    """Each different picture that can be described, with the ids of all its places."""
    by: dict[str, list[Picture]] = {}
    for p in found:
        if not p.why:
            by.setdefault(p.key, []).append(p)
    return [(same[0], tuple(p.id for p in same)) for same in by.values()]


def _hidden(node) -> bool:
    """Word's own switch for a drawing that is not shown. A hidden shape on a slide never gets here."""
    around = next(node.iterancestors("{*}inline", "{*}anchor"), None)
    named = around.find("{*}docPr") if around is not None else None
    return named is not None and named.get("hidden", "0") not in OFF


def _stored(node, source) -> bytes:
    blip = node if node.tag in qs("a:blip v:imagedata") else next(node.iter(q("a:blip")), None)
    if blip is None:  # ink
        raise Unreadable("format")
    link = blip.get(q("r:embed")) or blip.get(q("r:id"))
    if not link:
        raise Unreadable("outside" if blip.get(q("r:link")) else "format")
    rel = source.rels.get(link)
    if rel is None or rel.is_external:
        raise Unreadable("outside" if rel is not None else "damaged")
    return rel.target_part.blob


def _shown(node) -> tuple[float, float, float, float]:
    """What the page shows of the stored picture, each side as a share of it."""
    if node.tag == q("v:imagedata"):
        l, t, r, b = (_share(node.get(f"crop{side}")) for side in ("left", "top", "right", "bottom"))
        return _within(l, t, 1 - r, 1 - b)
    fill = node.getparent() if node.tag == q("a:blip") else node if etree.QName(node).localname == "blipFill" else \
        next(e for e in node.iter() if etree.QName(e).localname == "blipFill")

    def sides(rect):
        return [int(rect.get(k, "0").rstrip("%") or 0) / 100_000 if rect is not None else 0 for k in "ltrb"]
    try:
        l, t, r, b = sides(at(fill, "a:srcRect"))
        # A fill stretched past its shape's edges is cut there too: those insets are below nought.
        fl, ft, fr, fb = (min(0, x) for x in sides(at(fill, "a:stretch a:fillRect")))
    except ValueError:
        raise Unreadable("damaged") from None
    wide, high = (1 - l - r) / (1 - fl - fr), (1 - t - b) / (1 - ft - fb)
    return _within(l - fl * wide, t - ft * high, 1 - r + fr * wide, 1 - b + fb * high)


def _share(text: str | None) -> float:
    """The old drawings' fractions: 0.25, or 16384f, in 65,536ths."""
    try:
        return float(text[:-1]) / 65_536 if text and text.endswith("f") else float(text or 0)
    except ValueError:
        raise Unreadable("damaged") from None


def _within(*sides: float) -> tuple[float, float, float, float]:
    l, t, r, b = (round(min(1.0, max(0.0, x)), 7) for x in sides)
    if l >= r or t >= b:
        raise Unreadable("hidden")
    return l, t, r, b


# ---------------------------------------------------------------- opening one

def _open(stored: bytes) -> Image.Image:
    """Its header alone: nothing is unpacked before its size is known."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            image = Image.open(io.BytesIO(stored), formats=FORMATS)
    except Image.DecompressionBombError:
        raise Unreadable("huge") from None
    except Exception:  # a library's own message may repeat what the file holds
        raise Unreadable("format") from None
    if image.width * image.height > MAX_PIXELS:
        raise Unreadable("huge")
    return image


def _box(image: Image.Image, crop) -> tuple[int, int, int, int]:
    """In pixels, inwards: no pixel that is partly cropped away is kept."""
    w, h = image.size
    box = (math.ceil(round(crop[0] * w, 3)), math.ceil(round(crop[1] * h, 3)),
           math.floor(round(crop[2] * w, 3)), math.floor(round(crop[3] * h, 3)))
    if box[0] >= box[2] or box[1] >= box[3]:
        raise Unreadable("hidden")
    return box


def _turned(crop, orientation: int):
    """The same crop on the picture once it is upright."""
    l, t, r, b = crop
    x, y = (l, r), (t, b)
    back = lambda side: (1 - side[1], 1 - side[0])  # noqa: E731
    across, down = {2: (back(x), y), 3: (back(x), back(y)), 4: (x, back(y)), 5: (y, x), 6: (back(y), x),
                    7: (back(y), back(x)), 8: (y, back(x))}.get(orientation, (x, y))
    return across[0], down[0], across[1], down[1]


def _limited(w: int, h: int, most: int) -> tuple[int, int]:
    scale = min(1.0, most / max(w, h))
    return max(1, round(w * scale)), max(1, round(h * scale))


def _size(stored: bytes, crop) -> tuple[int, int]:
    image = _open(stored)
    try:
        turned = image.getexif().get(ORIENTATION, 1) in (5, 6, 7, 8) and image.format != "TIFF"  # Pillow gives a TIFF's turned
    except Exception:
        turned = False
    if image.format == "TIFF":
        crop = _turned(crop, image.getexif().get(ORIENTATION, 1))
    l, t, r, b = _box(image, crop)
    w, h = _limited(r - l, b - t, MAX_SIDE)
    return (h, w) if turned else (w, h)


def _pixels(picture: Picture) -> Image.Image:
    """The picture as the page shows it, upright, in a new image that holds nothing else."""
    image = _open(picture.stored)
    try:
        orientation = image.getexif().get(ORIENTATION, 1)
        tiff = image.format == "TIFF"  # Pillow turns one of these itself, as it loads
        image.seek(0)
        image.load()
        shown = image.crop(_box(image, _turned(picture.crop, orientation) if tiff else picture.crop))
        if shown.mode.startswith(("I", "F")):  # 16 bits a pixel, or more: brought down to 8
            low, high = shown.convert("F").getextrema()
            scale = 255 / max(high, 255) if low >= 0 else 1
            shown = shown.convert("F").point(lambda v: v * scale + 0).convert("L")
        if "A" in shown.mode or "a" in shown.mode or "transparency" in image.info:
            shown = _on_paper(shown.convert("RGBA"))
        made = Image.new("RGB", shown.size)
        made.paste(shown.convert("RGB"))
        if not tiff and orientation in range(2, 9):
            turn = Image.Exif()
            turn[ORIENTATION] = orientation
            made.getexif().update(turn)
            made = ImageOps.exif_transpose(made)
            bare = Image.new("RGB", made.size)
            bare.paste(made)
            made = bare
        return made
    except Unreadable:
        raise
    except Exception:
        raise Unreadable("damaged") from None


def _on_paper(image: Image.Image) -> Image.Image:
    """What shows through is white, or dark where what is drawn is itself nearly white. So nothing stays in the colour of
    a pixel that can't be seen."""
    alpha = image.getchannel("A")
    seen = alpha.point(lambda a: 255 if a > 127 else 0)
    light = seen.getbbox() is not None and ImageStat.Stat(image.convert("RGB").convert("L"), seen).mean[0] > 215
    paper = Image.new("RGBA", image.size, (48, 48, 48, 255) if light else (255, 255, 255, 255))
    return Image.alpha_composite(paper, image)


def clean(picture: Picture) -> bytes:
    image = _pixels(picture)
    size = _limited(*image.size, MAX_SIDE)
    out = io.BytesIO()
    (image if size == image.size else image.resize(size, Image.Resampling.LANCZOS)).save(out, "PNG")
    return out.getvalue()


def small(picture: Picture) -> bytes:
    image = _pixels(picture)
    image.thumbnail((SMALL_SIDE, SMALL_SIDE))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=82)
    return out.getvalue()


# ---------------------------------------------------------------- what is said of the rest

def because(left: list[dict[str, Any]]) -> list[str]:
    """'2 in a format that can't be read; …', a sentence for each reason there is. left: {"parts", "count", "why"}."""
    return [f"{n} {words}." for why, words in WHY.items() if (n := sum(x["count"] for x in left if x["why"] == why))]


def unread(left: list[dict[str, Any]]) -> tuple[str, tuple[str, ...]]:
    from document.read import SENTENCES
    parts = sorted({i for x in left for i in x["parts"]}, key=lambda i: int(i[1:]))
    return " ".join([SENTENCES["pictures"].format(n=sum(x["count"] for x in left)), *because(left)]), tuple(parts)
