"""Whether the words at a place in a file are light or dark (V2.1), so that a mark behind them can be read. By code alone.

    WordColours(walker).light(props, p)     props: the run properties the words will have; p: the paragraph they go in
    SlideColours(walker).light(props, p)    the same for PowerPoint

Each looks for the words' own colour where Office does, the nearest first: the run, its styles, the table's, what lies
behind. Where that can't be worked out (Word's "automatic", a gradient, a table style the file doesn't hold), it looks for
what is behind the words: on something dark they are taken to be light. Where neither says, they are dark, on white.
"""

import colorsys
from typing import Any, NamedTuple

from lxml import etree

from document.read import SP, TBL, TC, TR, VAL, at, holder_of, holders, on, q, qs, said_of

RGB = tuple[float, float, float]
WHITE: RGB = (1.0, 1.0, 1.0)
# A dark red and yellow are as easy to read on words this bright (WCAG's contrast); on any brighter, the red is easier.
LIGHT_ABOVE = 0.27
DARK_BELOW = 0.18  # black and white are as easy to read on this; on any darker, white is
NAMED = {"white": WHITE, "black": (0.0, 0.0, 0.0), "red": (1.0, 0.0, 0.0), "yellow": (1.0, 1.0, 0.0)}
FILLS = qs("a:solidFill a:gradFill a:noFill a:blipFill a:pattFill a:grpFill")
# PowerPoint's own first choice of table style. A file may name it and not hold it: its first row is white on a colour.
MEDIUM_STYLE_2 = "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}"


def brightness(colour: RGB) -> float:
    r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in colour)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def judged(text: RGB | None, behind: RGB | None) -> bool:
    if text is not None:
        return brightness(text) > LIGHT_ABOVE
    return behind is not None and brightness(behind) < DARK_BELOW


def from_hex(said: str | None) -> RGB | None:
    try:
        return tuple(int(said[i:i + 2], 16) / 255 for i in (0, 2, 4)) if said and len(said) == 6 else None
    except ValueError:  # "auto", or no colour
        return None


def drawn(holder, scheme: dict[str, RGB]) -> RGB | None:
    """The colour an element of DrawingML holds (a:solidFill, a:fontRef), with what is done to it."""
    node = next(iter(holder), None) if holder is not None else None
    if node is None:
        return None
    kind, said = etree.QName(node).localname, node.get("val", "")
    colour = (from_hex(said) if kind == "srgbClr" else from_hex(node.get("lastClr")) if kind == "sysClr" else
              scheme.get(said) if kind == "schemeClr" else NAMED.get(said) if kind == "prstClr" else None)
    for change in node if colour is not None else ():
        try:
            by = int(change.get("val", "")) / 100000
        except ValueError:
            continue
        name = etree.QName(change).localname
        if name in ("lumMod", "lumOff"):
            h, light, s = colorsys.rgb_to_hls(*colour)
            colour = colorsys.hls_to_rgb(h, min(1.0, max(0.0, light * by if name == "lumMod" else light + by)), s)
        elif name == "shade":
            colour = tuple(c * by for c in colour)
        elif name == "tint":
            colour = tuple(1 - (1 - c) * by for c in colour)
    return colour


def scheme_of(theme, mapping) -> dict[str, RGB]:
    """A theme's colours by name, and by the names a master maps to them (tx1 → dk1)."""
    found = theme.find(f".//{q('a:clrScheme')}") if theme is not None else None
    own = {etree.QName(e).localname: c for e in (found if found is not None else ()) if (c := drawn(e, {})) is not None}
    usual = {"tx1": "dk1", "bg1": "lt1", "tx2": "dk2", "bg2": "lt2"}
    return own | {name: own[to] for name, to in {**usual, **dict(mapping.attrib if mapping is not None else {})}.items() if to in own}


def table_parts(first_row: bool, last_row: bool, first_col: bool, last_col: bool, row: int, rows: int, col: int, cols: int) -> list[str]:
    """Which of a table style's special parts a cell is in, the strongest first."""
    return [name for name, is_ in (("firstRow", first_row and row == 0), ("lastRow", last_row and row == rows - 1),
                                   ("firstCol", first_col and col == 0), ("lastCol", last_col and col == cols - 1)) if is_]


def cell_at(cell, row_tag: str, table_tag: str, cell_tag: str):
    """(the table, and the cell's row, rows, column, columns) or None."""
    row, table = (next(cell.iterancestors(t), None) for t in (row_tag, table_tag))
    if table is None:
        return None
    rows, cells = [r for r in table.iter(row_tag) if next(r.iterancestors(table_tag)) is table], row.findall(cell_tag)
    return table, (rows.index(row), len(rows), cells.index(cell) if cell in cells else -1, len(cells))


# ---------------------------------------------------------------- Word

class WordColours:
    def __init__(self, walker):
        self.walker = walker
        theme = next((walker.tree(p) for p in walker.linked(walker.main, "/theme")), None)
        self.scheme = scheme_of(theme, None)

    def light(self, props, p) -> bool:
        named = at(props, "w:rStyle")
        nearest = [props, *(at(s, "w:rPr") for s in (self.walker.chain(named.get(VAL)) if named is not None else []))]
        styles, table = self.walker.styles_of(p), self._table(p)
        defaults = at(next(iter(self.walker.styles.values())).getparent(), "w:docDefaults w:rPrDefault w:rPr") if self.walker.styles else None
        text = next((e.get(VAL) for s in (*nearest, *(at(s, "w:rPr") for s in styles), *(at(s, "w:rPr") for s in table), defaults)
                     if (e := at(s, "w:color")) is not None), None)
        shaded = [*(at(s, "w:shd") for s in nearest), at(p, "w:pPr w:shd"), *(at(s, "w:pPr w:shd") for s in styles)]
        for cell in p.iterancestors(TC):
            shaded.append(at(cell, "w:tcPr w:shd"))
        shaded += [*(at(s, "w:tcPr w:shd") for s in table)]
        behind = next((c for e in shaded if e is not None and (c := from_hex(e.get(q("w:fill")))) is not None), None)
        return judged(from_hex(text), behind or self._box(p) or self._page(p))

    def _table(self, p) -> list:
        """The parts of its table's style that the paragraph's cell is in, then the style itself and those it is based on."""
        cell = next(p.iterancestors(TC), None)
        found = cell_at(cell, TR, TBL, TC) if cell is not None else None
        named = at(found[0], "w:tblPr w:tblStyle") if found else None
        if named is None:
            return []
        look = at(found[0], "w:tblPr w:tblLook")

        def has(name: str, bit: int) -> bool:
            said = look.get(q(f"w:{name}")) if look is not None else None
            if said is not None:
                return said in ("1", "true", "on")
            try:
                return look is not None and bool(int(look.get(VAL, "0"), 16) & bit)
            except ValueError:
                return False
        mine = table_parts(has("firstRow", 0x20), has("lastRow", 0x40), has("firstColumn", 0x80), has("lastColumn", 0x100), *found[1])
        chain = self.walker.chain(named.get(VAL))
        return [e for part in mine for s in chain for e in s.findall(q("w:tblStylePr")) if e.get(q("w:type")) == part] + chain

    def _box(self, p) -> RGB | None:
        box = next((a for a in p.iterancestors() if etree.QName(a).localname == "wsp"), None)
        shape = next((e for e in box if etree.QName(e).localname == "spPr"), None) if box is not None else None
        return drawn(at(shape, "a:solidFill"), self.scheme)

    def _page(self, p) -> RGB | None:
        page = p.getroottree().getroot().find(q("w:background"))
        return from_hex(page.get(q("w:color"))) if page is not None else None


# ---------------------------------------------------------------- PowerPoint

class Behind(NamedTuple):
    roots: tuple[Any, Any, Any]  # the slide, its layout, its master
    scheme: dict[str, RGB]


class SlideColours:
    def __init__(self, walker):
        self.walker = walker  # with `slides`: a slide's XML → its part
        self.presentation = walker.presentation.element
        self.tables = next((t for n, t in walker.trees.items() if n.endswith("tableStyles.xml")), None)
        self.held: dict[Any, Behind] = {}

    def light(self, props, p) -> bool:
        root = p.getroottree().getroot()
        if root not in self.walker.slides:  # a slide's notes: dark words on a white page
            return False
        if root not in self.held:
            slide = self.walker.slides[root]
            (layout, _), (master, _) = self.walker.behind(slide)
            trees = root, self.walker.tree(layout), self.walker.tree(master)
            theme = next((self.walker.tree(t) for t in self.walker.linked(master, "/theme")), None)
            mapping = next((m for t in trees[:2] if (m := at(t, "p:clrMapOvr a:overrideClrMapping")) is not None), at(trees[2], "p:clrMap"))
            self.held[root] = Behind(trees, scheme_of(theme, mapping))
        behind = self.held[root]
        cell = next(p.iterancestors(q("a:tc")), None)
        text, back = self._cell(props, cell, behind) if cell is not None else self._shape(props, p, behind)
        return judged(text, back or self._slide(behind))

    def _first(self, holders_, scheme) -> tuple[bool, RGB | None]:
        """(whether any says, its colour) of the first that has a fill. One that isn't a plain colour says, and has none."""
        for holder in holders_:
            fill = next((e for e in holder if e.tag in FILLS), None) if holder is not None else None
            if fill is not None:
                return True, drawn(fill, scheme) if fill.tag == q("a:solidFill") else None
        return False, None

    def _shape(self, props, p, behind: Behind):
        scheme = behind.scheme
        shape = next(p.iterancestors(SP), None)
        if shape is None:
            return None, None
        ground = [at(s, "p:spPr") for s in (shape, *holders(shape, *behind.roots[1:]))]
        said, back = self._first(ground, scheme)
        if not said:
            back = drawn(at(shape, "p:style a:fillRef"), scheme) if (at(shape, "p:style a:fillRef") is not None
                                                                     and at(shape, "p:style a:fillRef").get("idx") != "0") else None
        if at(props, "a:hlinkClick") is not None and "hlink" in scheme:
            return scheme["hlink"], back
        _, own, *rest = said_of(p, at(shape, "p:txBody"), shape, *behind.roots[1:], self.presentation)
        for nearest, font in (((props, at(own, "a:defRPr")), at(shape, "p:style a:fontRef")), ([at(s, "a:defRPr") for s in rest], None)):
            said, colour = self._first(nearest, scheme)
            if said:
                return colour, back
            if font is not None and len(font):
                return drawn(font, scheme), back
        return scheme.get("tx1"), back

    def _cell(self, props, cell, behind: Behind):
        scheme = behind.scheme
        table, where = cell_at(cell, q("a:tr"), q("a:tbl"), q("a:tc"))
        look = at(table, "a:tblPr")
        has = lambda name: look is not None and look.get(name) in ("1", "true")  # noqa: E731
        mine = table_parts(has("firstRow"), has("lastRow"), has("firstCol"), has("lastCol"), *where)
        named = (at(look, "a:tableStyleId").text or "").strip() if at(look, "a:tableStyleId") is not None else ""
        style = next((s for s in self.tables if s.get("styleId") == named), None) if self.tables is not None else None
        parts = [e for name in (*mine, "wholeTbl") if (e := at(style, f"a:{name}")) is not None]
        said, back = self._first([at(cell, "a:tcPr"), *(at(e, "a:tcStyle a:fill") for e in parts)], scheme)
        told, text = self._first([props], scheme)
        if told:
            return text, back
        for e in parts:
            text = next((c for x in (at(e, "a:tcTxStyle") if at(e, "a:tcTxStyle") is not None else ())
                         if (c := drawn([x], scheme)) is not None), None)
            if text is not None:
                return text, back
        if style is None and named == MEDIUM_STYLE_2 and mine:
            return WHITE, back
        return (None if style is None and named else scheme.get("tx1")), back

    def _slide(self, behind: Behind) -> RGB | None:
        for root in behind.roots:
            ground = at(root, "p:cSld p:bg")
            if ground is not None:
                said, colour = self._first([at(ground, "p:bgPr")], behind.scheme)
                return colour if said else drawn(at(ground, "p:bgRef"), behind.scheme)
        return None
