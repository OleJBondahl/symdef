"""Where a string drawn in a slot sits, and the room it takes there."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from symdef.errors import InvalidValueError
from symdef.font import LINE_PITCH, FontMetrics, cap_height, extra_lines, text_width
from symdef.geometry import Box, Direction, Point
from symdef.model import Centre, Corner, Slot
from symdef.units import DEFAULT_GRID, Grid, ceil_divisions, from_divisions

type Anchor = Literal["start", "middle", "end"]

# A corner takes the anchor of its east or west half and the baseline of its north or south half.
# Per slot side: the text anchor and the baseline below the slot point as a fraction of the cap
# height. `slot_text` and the SVG output read this one table (D63).
SIDE_ALIGN: Mapping[Direction | Centre | Corner, tuple[Anchor, float]] = MappingProxyType(
    {
        Direction.E: ("start", 0.5),
        Direction.W: ("end", 0.5),
        Direction.N: ("middle", 0.0),
        Direction.S: ("middle", 1.0),
        Centre.C: ("middle", 0.5),
        Corner.NE: ("start", 0.0),
        Corner.SE: ("start", 1.0),
        Corner.SW: ("end", 1.0),
        Corner.NW: ("end", 0.0),
    }
)
# A turned slot reads bottom-up: N starts at the anchor, S ends there, E and W centre the text on
# it. The second number is how far east of the slot point the baseline sits, in cap heights.
TURNED_ALIGN: Mapping[Direction | Centre | Corner, tuple[Anchor, float]] = MappingProxyType(
    {
        Direction.N: ("start", 0.5),
        Direction.S: ("end", 0.5),
        Direction.E: ("middle", 1.0),
        Direction.W: ("middle", 0.0),
        Centre.C: ("middle", 0.5),
        Corner.NE: ("start", 1.0),
        Corner.SE: ("end", 1.0),
        Corner.SW: ("end", 0.0),
        Corner.NW: ("start", 0.0),
    }
)


@dataclass(frozen=True, slots=True)
class TextPlacement:
    """Where a slot's string is drawn.

    Attributes:
        point: The baseline point the text is anchored at, in module units.
        anchor: Which end of the text sits on `point`: `start`, `middle` or `end`.
        turned: True when the text reads bottom-up, rotated a quarter turn counter-clockwise about
            `point`.
    """

    point: Point
    anchor: Anchor
    turned: bool


def _base(slot: Slot, height: float, font: FontMetrics | None) -> TextPlacement:
    """Return where a one-line string of text height `height` is drawn in a slot, by the cap rule.

    The side picks the anchor and the baseline from `SIDE_ALIGN`, or from `TURNED_ALIGN` when the
    slot is turned; the shifts are in cap heights, which `font` gives (0.72 em with no font). The
    point does not depend on the string, because the anchor does the aligning.
    """
    cap = cap_height(font, height)
    if slot.turn:
        anchor, east = TURNED_ALIGN[slot.side]
        return TextPlacement(
            Point(slot.position.x + east * cap, slot.position.y), anchor, turned=True
        )
    anchor, south = SIDE_ALIGN[slot.side]
    return TextPlacement(
        Point(slot.position.x, slot.position.y + south * cap), anchor, turned=False
    )


def slot_text(
    slot: Slot,
    text: str,  # noqa: ARG001 - the anchor, not the length, aligns a text, so none moves the point
    height: float,
    font: FontMetrics | None,
    grid: Grid = DEFAULT_GRID,
) -> TextPlacement:
    """Return where a string of text height `height` is drawn in a slot, as one line (D95).

    The font's `text_block` rule sets the baseline: "cap" from `SIDE_ALIGN` and `TURNED_ALIGN`,
    "grid" as a one-row block (`slot_lines`, `grid` gives the divisions).
    """
    return slot_lines(slot, "", height, font, grid)[0]


def _span(anchor: Anchor, at: float, length: float) -> tuple[float, float]:
    """Return the interval of `length` that `anchor` puts around the coordinate `at`."""
    match anchor:
        case "start":
            return at, at + length
        case "middle":
            return at - length / 2, at + length / 2
        case "end":
            return at - length, at


def _before(slot: Slot) -> float:
    """Return the share of a text block before the slot point: it grows away from its side (D95)."""
    if isinstance(slot.side, Centre):
        return 0.5
    return (1 - (slot.side.dx if slot.turn else slot.side.dy)) / 2


def line_step(font: FontMetrics | None, height: float, cap: float, grid: Grid) -> float:
    """Return the step between stacked baselines, in module units, for a text box and its SVG.

    By "grid" a row of `height` in whole divisions, else `LINE_PITCH` times the cap height `cap`.
    """
    if font is not None and font.text_block == "grid":
        return from_divisions(grid, ceil_divisions(grid, height))
    return LINE_PITCH * cap


def row_shifts(before: float, count: int, pitch: float = LINE_PITCH) -> tuple[float, ...]:
    """Return each of `count` lines' shift from the first line's baseline, in cap heights (D95).

    `before` is the share of the block that lies before the first line, 0 to 1; the lines are
    `pitch` apart. Slot text and `text_tag` stack through this one function (D145).
    """
    lead = before * extra_lines(count, pitch)
    return tuple(pitch * i - lead for i in range(count))


def stack_shifts(slot: Slot, count: int, pitch: float = LINE_PITCH) -> tuple[float, ...]:
    """Return each of `count` lines' shift from a single line's baseline, in cap heights (D95)."""
    return row_shifts(_before(slot), count, pitch)


def _grid_block(
    slot: Slot, count: int, height: float, font: FontMetrics, grid: Grid
) -> list[float]:
    """Return each baseline by the "grid" rule: rows of `height` rounded up, top snapped down."""
    pitch = line_step(font, height, cap_height(font, height), grid)
    at = slot.position.x if slot.turn else slot.position.y
    top = (
        math.floor(
            (at - _before(slot) * (pitch + extra_lines(count, pitch))) / grid.division + 1e-9
        )
        * grid.division
    )
    return [top + i * pitch + font.ascent / font.units_per_em * height for i in range(count)]


def _grid_centre(slot: Slot, grid: Grid) -> float:
    """Return a centred text's place: the start edge plus half the divisions, floored (D96)."""
    length = slot.box[1] if slot.turn else slot.box[0]
    at = slot.position.y if slot.turn else slot.position.x
    whole = math.floor(length * grid.divisions_per_module / 2 + 1e-9)
    return at - length / 2 + from_divisions(grid, whole)


def _rows(
    slot: Slot, count: int, height: float, font: FontMetrics | None, grid: Grid
) -> tuple[TextPlacement, list[float]]:
    """Return the first line's placement and each of `count` rows' coordinate along the stack."""
    first = _base(slot, height, font)
    if font is not None and font.text_block == "grid":
        rows = _grid_block(slot, count, height, font, grid)
        if first.anchor == "middle":
            at = _grid_centre(slot, grid)
            point = Point(first.point.x, at) if first.turned else Point(at, first.point.y)
            first = TextPlacement(point, first.anchor, first.turned)
        return first, rows
    start = first.point.x if first.turned else first.point.y
    return first, [start + shift * cap_height(font, height) for shift in stack_shifts(slot, count)]


def slot_lines(
    slot: Slot, text: str, height: float, font: FontMetrics | None, grid: Grid = DEFAULT_GRID
) -> tuple[TextPlacement, ...]:
    """Return one placement for each newline-separated line of a text (D95).

    The font's `text_block` rule sets the rows: "cap" puts them `LINE_PITCH` cap heights apart,
    "grid" a whole number of `grid` divisions apart.
    """
    first, rows = _rows(slot, len(text.split("\n")), height, font, grid)
    turned = first.turned
    return tuple(
        TextPlacement(
            Point(r, first.point.y) if turned else Point(first.point.x, r), first.anchor, turned
        )
        for r in rows
    )


def _line_box(first: TextPlacement, row: float, width: float, back: float, ahead: float) -> Box:
    """Return the box of one line at row `row` of a stack that starts at `first`.

    It lies `back` behind its baseline and `ahead` in front of it.
    """
    if first.turned:
        low, high = _span(first.anchor, -first.point.y, width)
        return Box(Point(row - back, -high), Point(row + ahead, -low))
    left, right = _span(first.anchor, first.point.x, width)
    return Box(Point(left, row - back), Point(right, row + ahead))


def _depths(font: FontMetrics | None, height: float, grid: Grid) -> tuple[float, float]:
    """Return how far a line's box lies behind and ahead of its baseline."""
    if font is not None and font.text_block == "grid":
        back = font.ascent / font.units_per_em * height
        return back, line_step(font, height, cap_height(font, height), grid) - back
    return cap_height(font, height), 0.0


def _widths(lines: Sequence[str], height: float, font: FontMetrics | None) -> list[float]:
    """Return each line's width, measuring each distinct string once."""
    measured = {line: text_width(font, line, height) for line in dict.fromkeys(lines)}
    return [measured[line] for line in lines]


def _block_box(
    slot: Slot, widths: Sequence[float], height: float, font: FontMetrics | None, grid: Grid
) -> Box:
    """Return the union of the boxes of a stack of lines of these widths."""
    first, rows = _rows(slot, len(widths), height, font, grid)
    back, ahead = _depths(font, height, grid)
    return Box.union(
        *(_line_box(first, r, w, back, ahead) for r, w in zip(rows, widths, strict=True))
    )


def text_box(
    slot: Slot, text: str, height: float, font: FontMetrics | None, grid: Grid = DEFAULT_GRID
) -> Box:
    """Return the extent of a string drawn in a slot: the union of its lines' boxes.

    By "cap" a line is its width by one cap height; by "grid" a whole row, an ascent behind the
    baseline and the rest ahead. Each distinct line is measured once.
    """
    return _block_box(slot, _widths(text.split("\n"), height, font), height, font, grid)


def text_boxes_prefix(
    slot: Slot,
    lines: Sequence[str],
    height: float,
    font: FontMetrics | None,
    grid: Grid = DEFAULT_GRID,
) -> tuple[Box, ...]:
    """Return the box of each prefix of `lines`: the k-th is `text_box` of the first k lines.

    Each distinct line is measured once for all prefixes. No lines give no boxes. A line holding
    a newline raises `InvalidValueError`: give each row as its own entry.
    """
    if any("\n" in line for line in lines):
        msg = "text_boxes_prefix takes one row per entry; split the text at its newlines first"
        raise InvalidValueError(msg)
    widths = _widths(lines, height, font)
    return tuple(_block_box(slot, widths[:k], height, font, grid) for k in range(1, len(lines) + 1))
