"""Free text: one `<text>` tag in millimetres, and where a box's corner puts its baseline (D100)."""

from collections.abc import Sequence
from typing import Literal
from xml.sax.saxutils import quoteattr

from symdef.errors import InvalidValueError
from symdef.font import FontMetrics, cap_height, text_width
from symdef.geometry import Box, Point, Weight
from symdef.slottext import Anchor, TextPlacement, row_shifts
from symdef.svg import _num, check_colour, slot_text_tag

type Corner = Literal["NW", "NE", "SW", "SE"]
type At = Literal["baseline", "top", "centre"]

_ANCHOR: dict[str, Anchor] = {"W": "start", "E": "end"}


def _baseline_shift(at: At, font: FontMetrics | None, height_mm: float) -> float:
    """Return how far the baseline sits from the point for `at`, across the line (D117)."""
    if at == "baseline":
        return 0.0
    if at not in ("top", "centre"):
        msg = f"text_tag: at {at!r} is not valid; use 'baseline', 'top' or 'centre'"
        raise InvalidValueError(msg)
    if font is None:
        msg = f"text_tag: at={at!r} needs the font's ascent; pass font= or use at='baseline'"
        raise InvalidValueError(msg)
    ascent = font.ascent / font.units_per_em * height_mm
    return ascent if at == "top" else ascent - height_mm / 2


def text_tag(  # noqa: PLR0913 - one free text tag is these things
    content: str,
    point: Point,
    height_mm: float,
    *,
    anchor: Anchor,
    font_family: str,
    turn: bool = False,
    weight: Weight = Weight.NORMAL,
    tint: str | None = None,
    muted: str | None = None,
    classes: str = "",
    at: At = "baseline",
    font: FontMetrics | None = None,
    data: Sequence[tuple[str, str]] = (),
) -> str:
    """Return the SVG `<text>` fragment in millimetres, anchored at `point`: one tag per line.

    A `content` with line breaks stacks its lines as slot text does (D95): `LINE_PITCH` cap
    heights apart, each row upright (or turned as one) and in reading order, the first line at
    `point` and the next ones after it, or the block centred on `point` with `at="centre"`. A
    one-line `content` gives the one tag it always did (D145).

    `height_mm` is the font size. `anchor` says which end of the text sits on `point`. `turn`
    rotates the text -90 degrees about the baseline point. `Weight.THICK` is `font-weight="bold"`.
    The fill is `muted` when given, else `tint`, else black; each is `#rgb`, `#rrggbb` or a colour
    name. `font_family` is escaped here for the attribute. `classes` is the element's `class`,
    left out when empty. `data` is `(name, value)` pairs written as `data-NAME="value"` after the
    `class` on every line's tag, values escaped (D146); a bad or repeated name raises.

    `at` says what `point` is across the line. `baseline` (the default) is the baseline. `top` is
    the top of the em box, so the baseline lies `ascent` below it (right of it when turned).
    `centre` is the middle of the em box, so the baseline lies `ascent - height_mm / 2` below
    it; with `turn` the text then reads upward centred on `point`. `top` and `centre` take
    `ascent` from `font`. With a `font` each tag carries `textLength`, the line's `text_width`,
    so every viewer draws the measured width (D149). Raises `InvalidValueError` for a bad colour,
    an `at` that is not one of
    the three, and `top` or `centre` with no `font`.
    """
    check_colour("tint", tint)
    check_colour("muted", muted)
    shift = _baseline_shift(at, font, height_mm)
    lines = content.split("\n")
    pitch = cap_height(font, height_mm)
    tags = []
    for line, row in zip(
        lines, row_shifts(0.5 if at == "centre" else 0.0, len(lines)), strict=True
    ):
        across = shift + row * pitch
        x, y = (point.x + across, point.y) if turn else (point.x, point.y + across)
        tags.append(
            slot_text_tag(
                (_num(x), _num(y)),
                _num(height_mm),
                anchor=anchor,
                fill=muted or tint or "#000",
                family=quoteattr(font_family),
                content=line,
                turn=turn,
                bold=weight is Weight.THICK,
                classes=classes,
                data=data,
                font=font,
            )
        )
    return "".join(tags)


def corner_text(
    box: Box, corner: Corner, height: float, font: FontMetrics | None, *, turn: bool = False
) -> TextPlacement:
    """Return where a one-line text of `height` sits at a corner of `box`, as `slot_text` does.

    The text hangs inside the box on that corner: `W` corners start at the box's west edge and `E`
    corners end at its east edge; `N` corners put the capitals' top on the north edge, `S` corners
    put the baseline on the south edge. The result is upright, in the box's own unit.

    With `turn` the text reads bottom-up, the same rule turned a quarter counter-clockwise: `S`
    corners start the text at the south edge and `N` corners end it at the north edge; `W` corners
    put the capitals' top on the west edge and `E` corners the baseline on the east edge.

    Raises `InvalidValueError` for a corner that is not one of the four.
    """
    if corner not in ("NW", "NE", "SW", "SE"):
        msg = f"corner_text: corner {corner!r} is not valid; use 'NW', 'NE', 'SW' or 'SE'"
        raise InvalidValueError(msg)
    north, west = corner[0] == "N", corner[1] == "W"
    if turn:
        x = box.min.x + cap_height(font, height) if west else box.max.x
        y = box.min.y if north else box.max.y
        return TextPlacement(Point(x, y), "end" if north else "start", turned=True)
    x = box.min.x if west else box.max.x
    y = box.min.y + cap_height(font, height) if north else box.max.y
    return TextPlacement(Point(x, y), _ANCHOR[corner[1]], turned=False)


def text_ink_box(  # noqa: PLR0913 - one text box is these things
    content: str,
    point: Point,
    height_mm: float,
    *,
    anchor: Anchor,
    font: FontMetrics | None,
    turn: bool = False,
) -> Box:
    """Return the box of one line of `text_tag`: its width by one cap height.

    It is `corner_text` read the other way: `anchor` says which end of the text sits on `point`,
    and the capitals stand above the baseline, so the box runs from `cap_height` above `point` to
    it. With `turn` the text reads bottom-up (-90 about `point`): the box lies west of `point`,
    from it up by the width for `start`, down for `end`. A one-line text only; `at` and
    stacked lines are the caller's to place.
    """
    width = text_width(font, content, height_mm)
    cap = cap_height(font, height_mm)
    start = {"start": 0.0, "middle": -width / 2, "end": -width}[anchor]
    if turn:
        return Box(Point(point.x - cap, point.y - start - width), Point(point.x, point.y - start))
    return Box(Point(point.x + start, point.y - cap), Point(point.x + start + width, point.y))
