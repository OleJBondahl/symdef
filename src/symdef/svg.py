"""Deterministic SVG rendering of symbols."""

import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import replace
from xml.sax.saxutils import escape, quoteattr

from symdef.boxes import body_box, elements_box, keepout_box, slot_box
from symdef.errors import InvalidValueError, UnknownNameError
from symdef.font import FontMetrics, text_width
from symdef.geometry import (
    Arc,
    Box,
    Circle,
    Element,
    Fill,
    Line,
    Point,
    Polyline,
    Style,
    Text,
    Weight,
    arc_point,
    arc_sweep,
)
from symdef.model import Anchor, Port, Slot, Symbol
from symdef.required import required_ids
from symdef.slottext import SIDE_ALIGN, TURNED_ALIGN, stack_shifts
from symdef.units import DEFAULT_MODULE_MM

_HALF_TURN = 180
_FULL_TURN = 360
_MARGIN = 1.0
_DASHED = ' stroke-dasharray="0.5 0.25"'
_DASH_DOT = ' stroke-dasharray="1 0.25 0.0625 0.25"'
_MAX_GRID_DOTS = 10_000

# Annotation sizes and colours (D33). Port and anchor label boxes are 1 em wide per character, a
# little wider than the glyphs on purpose, so a label never touches the edge of the view; slot
# label boxes are 0.6 em per character (0.18 M at size 0.3), the guide's own text width.
_LANE_HALF_WIDTH = 0.25
_PORT_FONT = 0.6
_PORT_COLOUR = "#d00"
_ANCHOR_FONT = 0.4
_ANCHOR_HALF = 0.2
_ANCHOR_LABEL_GAP = 0.75
_ANCHOR_COLOUR = "#088"
_SLOT_FONT = 0.3
_SLOT_LABEL_WIDTH = 0.18
_SLOT_COLOUR = "#06c"
_SAMPLE_COLOUR = "#c60"
_BODY_STYLE = 'fill="none" stroke="#0a0" stroke-width="0.05" stroke-dasharray="0.2 0.2"'
_KEEPOUT_STYLE = (
    'fill="none" stroke="#a0a" stroke-width="0.05" stroke-dasharray="0.2 0.2" '
    'stroke-dashoffset="0.2"'
)
_SLOT_STYLE = (
    f'fill="{_SLOT_COLOUR}" fill-opacity="0.12" stroke="{_SLOT_COLOUR}" stroke-width="0.03"'
)
_LANE_STYLE = f'fill="{_PORT_COLOUR}" fill-opacity="0.15" stroke="none"'

# Sample text (guide section 6). A capital is about 0.72 of the font size tall, so a baseline
# 0.36 below the slot point centres it there, and 0.72 below hangs it under the slot point.
_TEXT_WIDTH = 0.6
_SAMPLE_MAX_SIZE = 1.0
_CAP_HEIGHT = 0.72
_CAP_CENTRE = _CAP_HEIGHT / 2
_SAMPLE_ALIGN = {side: (anchor, f * _CAP_HEIGHT) for side, (anchor, f) in SIDE_ALIGN.items()}
# What XML 1.0 cannot carry: most C0 controls, lone surrogates, U+FFFE and U+FFFF.
_XML_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\U0000fffe\U0000ffff]")
_GROUP_OPEN = '<g fill="none" stroke="#000" stroke-linecap="butt" stroke-linejoin="miter">'


def _num(value: float) -> str:
    """Format a number with at most 4 decimals, no trailing zeros and no negative zero.

    NaN and infinity have no SVG spelling and are written as `0` (D32), so the output stays
    well formed for a hand-built symbol.
    """
    if not math.isfinite(value):
        return "0"
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


def _content(text: str) -> str:
    r"""Make text safe as XML character data (D32).

    A character XML 1.0 cannot carry becomes U+FFFD. `&`, `<` and `>` become entities and a
    carriage return becomes `&#13;`, so no `\r` byte reaches the file and a parser reads it back.
    A line feed or a tab is left as it is: XML keeps both.
    """
    return escape(_XML_ILLEGAL.sub("\U0000fffd", text), {"\r": "&#13;"})


_COLOUR = re.compile(r"#(?:[0-9A-Fa-f]{3}|[0-9A-Fa-f]{6})|[A-Za-z]+")


def check_colour(name: str, colour: str | None) -> None:
    """Raise InvalidValueError unless a colour is `#rgb`, `#rrggbb` or a letters-only colour name.

    The check keeps a caller's colour from injecting markup into an attribute (D57); `name` is
    the keyword it came in.
    """
    if colour is not None and _COLOUR.fullmatch(colour) is None:
        message = f"{name} must be #rgb, #rrggbb or a colour name, not {colour!r}"
        raise InvalidValueError(message)


def check_tint(tint: str | None) -> None:
    """Raise InvalidValueError unless a tint is `#rgb`, `#rrggbb` or a letters-only colour name."""
    check_colour("tint", tint)


_DATA_NAME = re.compile(r"[a-z][a-z0-9-]*")
_WHITESPACE = re.compile(r"\s")


def _attr(value: str) -> str:
    """Make text safe inside a double-quoted attribute value (D146)."""
    return _content(value).replace('"', "&quot;").replace("\n", "&#10;").replace("\t", "&#9;")


def id_attr(ident: str) -> str:
    """Return ` id="..."`, or nothing for an empty `ident`; whitespace raises (D146).

    Raises InvalidValueError for an `ident` that holds whitespace, which SVG forbids in an id.
    """
    if _WHITESPACE.search(ident):
        message = f"ident {ident!r} must not contain whitespace"
        raise InvalidValueError(message)
    return f' id="{_attr(ident)}"' if ident else ""


def class_attr(classes: str) -> str:
    """Return ` class="..."`, escaped, or nothing for an empty `classes` (D146)."""
    return f" class={quoteattr(classes)}" if classes else ""


def data_attrs(data: Sequence[tuple[str, str]]) -> str:
    """Return ` data-NAME="value"` for each pair in order, values escaped (D146).

    Raises InvalidValueError for a name that does not match `[a-z][a-z0-9-]*` or that repeats.
    """
    names = [name for name, _ in data]
    for name in names:
        if _DATA_NAME.fullmatch(name) is None:
            message = f"data name {name!r} must match [a-z][a-z0-9-]*"
            raise InvalidValueError(message)
    if len(set(names)) != len(names):
        message = f"data names must be unique, got {names!r}"
        raise InvalidValueError(message)
    return "".join(f' data-{name}="{_attr(value)}"' for name, value in data)


def title_tag(title: str) -> str:
    """Return `<title>...</title>` with the text escaped, or nothing for an empty `title` (D146)."""
    return f"<title>{_content(title)}</title>" if title else ""


def group_open(muted: str | None = None, identity: str = "") -> str:
    """Return the opening `<g>` of a symbol: black strokes, or the muted colour's.

    `identity` is the finished `id` and `data-*` attributes, written first.
    """
    base = _GROUP_OPEN if muted is None else _GROUP_OPEN.replace('"#000"', f'"{muted}"')
    return base.replace("<g", f"<g{identity}", 1)


def _stroke(
    weight: Weight,
    fill: Fill = Fill.NONE,
    style: Style = Style.SOLID,
    tint: str | None = None,
    muted: str | None = None,
) -> str:
    """Return the closing attributes of a stroked shape: dashed when asked, black when solid.

    A tinted shape takes the tint colour, or none when no tint is given. A muted shape is dotted
    at the normal stroke width and filled, when it is filled at all, in the muted colour.
    """
    dashed = {Style.DASHED: _DASHED, Style.DASH_DOT: _DASH_DOT}.get(style, "")
    if muted is not None:
        pattern = _num(Weight.NORMAL.value)
        dashed = f' stroke-dasharray="{pattern} {pattern}"'
    if muted is not None and fill is not Fill.NONE:
        solid = f' fill="{muted}"'
    elif fill is Fill.SOLID:
        solid = ' fill="#000"'
    elif fill is Fill.TINT:
        colour = "none" if tint is None else tint
        solid = f' fill="{colour}"'
    else:
        solid = ""
    return f'stroke-width="{_num(weight.value)}"{dashed}{solid}/>'


def _arc(arc: Arc, muted: str | None) -> str:
    """Render an arc as a path, clockwise on screen from its start to its end angle.

    A full circle has coincident endpoints, which SVG draws as nothing, so it becomes two half
    arcs through the opposite point.
    """
    start = arc_point(arc, arc.start_deg)
    sweep = arc_sweep(arc)
    r = _num(arc.radius)
    move = f"M {_num(start.x)} {_num(start.y)} A {r} {r} 0 "
    if sweep == _FULL_TURN:
        mid = arc_point(arc, arc.start_deg + _HALF_TURN)
        d = f"{move}0 1 {_num(mid.x)} {_num(mid.y)} A {r} {r} 0 0 1 {_num(start.x)} {_num(start.y)}"
    else:
        end = arc_point(arc, arc.end_deg)
        large = 1 if sweep > _HALF_TURN else 0
        d = f"{move}{large} 1 {_num(end.x)} {_num(end.y)}"
    return f'<path d="{d}" {_stroke(arc.weight, style=arc.style, muted=muted)}'


def _text(text: Text, muted: str | None) -> str:
    """Render a text label, middle-anchored, in black (or the muted colour) without a stroke.

    The guide makes a text element a box centred on its position, so the baseline is a cap-centre
    below it (D33) and the capitals are centred on the position.
    """
    baseline = text.position.y + _CAP_CENTRE * text.height
    return (
        f'<text x="{_num(text.position.x)}" y="{_num(baseline)}" '
        f'font-size="{_num(text.height)}" text-anchor="middle" '
        f'fill="{"#000" if muted is None else muted}" stroke="none" '
        f'font-family="sans-serif">{_content(text.content)}</text>'
    )


def _element(element: Element, tint: str | None, muted: str | None = None) -> str:
    """Render one element as an SVG tag."""
    match element:
        case Line(start=s, end=e, weight=weight, style=style):
            return (
                f'<line x1="{_num(s.x)}" y1="{_num(s.y)}" x2="{_num(e.x)}" y2="{_num(e.y)}" '
                f"{_stroke(weight, style=style, muted=muted)}"
            )
        case Polyline(points=points, closed=closed, fill=fill, weight=weight, style=style):
            tag = "polygon" if closed else "polyline"
            pts = " ".join(f"{_num(p.x)},{_num(p.y)}" for p in points)
            return f'<{tag} points="{pts}" {_stroke(weight, fill, style, tint, muted)}'
        case Circle(center=c, radius=r, fill=fill, weight=weight):
            return (
                f'<circle cx="{_num(c.x)}" cy="{_num(c.y)}" r="{_num(r)}" '
                f"{_stroke(weight, fill, tint=tint, muted=muted)}"
            )
        case Arc() as arc:
            return _arc(arc, muted)
        case Text() as text:
            return _text(text, muted)


def _centred(at: Point, half_w: float, half_h: float) -> Box:
    """Return the box of the given half sizes around a point."""
    return Box(Point(at.x - half_w, at.y - half_h), Point(at.x + half_w, at.y + half_h))


def _union(boxes: Sequence[Box]) -> Box:
    """Return the smallest box holding every box; the caller passes at least one."""
    return Box(
        Point(min(b.min.x for b in boxes), min(b.min.y for b in boxes)),
        Point(max(b.max.x for b in boxes), max(b.max.y for b in boxes)),
    )


def _label(  # noqa: PLR0913 - one text tag is these six things
    css: str, at: Point, size: float, *, anchor: str, colour: str, content: str
) -> str:
    """Render one annotation or sample text; `at.y` is the baseline."""
    return (
        f'<text class="{css}" x="{_num(at.x)}" y="{_num(at.y)}" font-size="{_num(size)}" '
        f'text-anchor="{anchor}" fill="{colour}" stroke="none" font-family="sans-serif">'
        f"{_content(content)}</text>"
    )


def _centred_label(css: str, at: Point, size: float, colour: str, content: str) -> str:
    """Render a middle-anchored text whose capitals are centred on `at` (D33)."""
    shifted = Point(at.x, at.y + _CAP_CENTRE * size)
    return _label(css, shifted, size, anchor="middle", colour=colour, content=content)


def _rect(box: Box, css: str, style: str) -> str:
    """Render a box as a rect; a box turned inside out (a hand-built slot) has no size."""
    return (
        f'<rect class="{css}" x="{_num(box.min.x)}" y="{_num(box.min.y)}" '
        f'width="{_num(max(0.0, box.width))}" height="{_num(max(0.0, box.height))}" {style}/>'
    )


def _label_at(port: Port) -> Point:
    """Return the centre of a port's id label, one module out along the port direction."""
    return Point(port.position.x + port.direction.dx, port.position.y + port.direction.dy)


def _lane_start(port: Port) -> Box:
    """Return the port end of its lane: a segment 0.5 M wide across the direction."""
    d = port.direction
    return _centred(port.position, _LANE_HALF_WIDTH * abs(d.dy), _LANE_HALF_WIDTH * abs(d.dx))


def _anchor_label_at(anchor: Anchor) -> Point:
    """Return the centre of an anchor's id label, 0.75 M out along the anchor direction."""
    d = anchor.direction
    return Point(
        anchor.position.x + _ANCHOR_LABEL_GAP * d.dx, anchor.position.y + _ANCHOR_LABEL_GAP * d.dy
    )


def _slot_label_box(slot: Slot) -> Box:
    """Return the box a slot's id label takes: just above the top edge of the slot box."""
    box = slot_box(slot)
    return Box(
        Point(box.min.x, box.min.y - 4 * _SLOT_FONT / 3),
        Point(box.min.x + _SLOT_LABEL_WIDTH * len(slot.id), box.min.y),
    )


def _annotation_boxes(symbol: Symbol) -> list[Box]:
    """Return every box the annotations occupy beyond the keep-out box, so nothing is clipped.

    A port label box is centred on the label point, half-width 0.3 M per id character and
    half-height 0.3 M (font-size 0.6); an anchor label box is 0.2 per character and 0.2 high; a
    lane counts from its start, 0.5 M wide.
    """
    boxes: list[Box] = []
    for port in symbol.ports:
        half = _PORT_FONT / 2
        boxes.append(_centred(_label_at(port), half * len(port.id), half))
        boxes.append(_lane_start(port))
    for anchor in symbol.anchors:
        half = _ANCHOR_FONT / 2
        boxes.append(_centred(anchor.position, _ANCHOR_HALF, _ANCHOR_HALF))
        boxes.append(_centred(_anchor_label_at(anchor), half * len(anchor.id), half))
    boxes.extend(_slot_label_box(slot) for slot in symbol.slots)
    return boxes


def _slot_id(slot: Slot) -> str:
    """Return a slot's id, the sort key of the slots."""
    return slot.id


def _slots_by_id(symbol: Symbol) -> list[Slot]:
    """Return the slots in id order (D33).

    Resolved JSON keeps slots in that order (D30), so a symbol read from a bundle must draw the
    same file as the one read from the sources.
    """
    return sorted(symbol.slots, key=_slot_id)


def _sample_size(slot: Slot, content: str) -> float:
    """Return the font size of a sample text: the largest of at most 1 M that fits the slot box.

    It fits when `0.6 * size * characters <= width` and `size <= height`. The size is rounded down
    to 4 decimals, the precision of the output, so what is written still fits. Nothing to draw
    (no text, or a box without a positive size) gives 0.
    """
    w, h = slot.box
    if not content or not (w > 0 and h > 0):
        return 0.0
    lines = content.split("\n")
    size = min(_SAMPLE_MAX_SIZE, h / len(lines), w / (_TEXT_WIDTH * max(map(len, lines))))
    return math.floor(size * 10_000) / 10_000


def _sampled(symbol: Symbol, texts: Mapping[str, str]) -> tuple[tuple[Slot, str, float], ...]:
    """Return the slots of the symbol that have a sample text, with the text and its size.

    A text for an id the symbol has no slot for is ignored; so is one that has nothing to draw.
    """
    found = []
    for slot in _slots_by_id(symbol):
        content = texts.get(slot.id, "")
        size = _sample_size(slot, content)
        if size > 0:
            found.append((slot, content, size))
    return tuple(found)


def _sample_text(slot: Slot, content: str, size: float) -> str:
    """Render a sample text upright in its slot box, aligned by the slot side (guide section 6).

    E: start at the slot point, centred on its y. W: end at the slot point, centred on its y.
    N: middle, baseline on the slot point. S: middle, hanging below the slot point (D33).
    """
    anchor, baseline = _SAMPLE_ALIGN[slot.side]
    at = Point(slot.position.x, slot.position.y + baseline * size)
    return _label("sample-text", at, size, anchor=anchor, colour=_SAMPLE_COLOUR, content=content)


def check_texts(
    symbol: Symbol, texts: Mapping[str, str] | None, required_slots: Sequence[str] = ()
) -> None:
    """Check `texts` against the slots of the symbol (D63); nothing is checked when it is None.

    Raises UnknownNameError naming every key that is not a slot id, and InvalidValueError naming
    the symbol and every required slot (`required_ids`) with no key; an empty string satisfies it.
    """
    if texts is None:
        return
    unknown = sorted(set(texts) - {slot.id for slot in symbol.slots})
    if unknown:
        valid = ", ".join(sorted(slot.id for slot in symbol.slots))
        msg = f"{symbol.name}: no such slot: {', '.join(unknown)}; the slots are {valid}"
        raise UnknownNameError(msg)
    missing = [i for i, _, _ in required_ids(symbol, required_slots) if i not in texts]
    if missing:
        message = f"{symbol.name}: no text for the required slot {', '.join(missing)}"
        raise InvalidValueError(message)


def slot_align(slot: Slot) -> tuple[str, float, float]:
    """Return the text anchor and the baseline shift, in cap heights, east and south of the point.

    A slot text reads left to right; a turned one reads bottom-up (D65).
    """
    if slot.turn:
        anchor, east = TURNED_ALIGN[slot.side]
        return anchor, east, 0.0
    anchor, south = SIDE_ALIGN[slot.side]
    return anchor, 0.0, south


def slot_text_tag(  # noqa: PLR0913 - one slot text tag is these things
    at: tuple[str, str],
    size: str,
    *,
    anchor: str,
    fill: str,
    family: str,
    content: str,
    turn: bool = False,
    bold: bool = False,
    classes: str = "",
    data: Sequence[tuple[str, str]] = (),
    font: FontMetrics | None = None,
) -> str:
    """Render one text at its baseline point; a turned one is rotated -90 about that point.

    `family` is the finished `font-family` attribute value, quotes included. `bold` adds
    `font-weight="bold"` (D100); `classes` adds a leading `class` (D117); `data` adds `data-*`
    after it (D146); `font` adds `textLength` and `lengthAdjust` last (D149), and
    `xml:space="preserve"` where SVG would collapse spaces; `text_tag` shares this code.
    """
    x, y = at
    cls = (f" class={quoteattr(classes)}" if classes else "") + data_attrs(data)
    rotate = f' transform="rotate(-90 {x} {y})"' if turn else ""
    weight = ' font-weight="bold"' if bold else ""
    measured = ""
    if font is not None:
        face = Weight.THICK if bold else Weight.NORMAL
        width = _num(text_width(font, content, float(size), face))
        if content != content.strip(" ") or "  " in content:
            measured = ' xml:space="preserve"'
        measured += f' textLength="{width}" lengthAdjust="spacingAndGlyphs"'
    return (
        f'<text{cls} x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" '
        f'fill="{fill}" stroke="none" font-family={family}{weight}{rotate}{measured}>'
        f"{_content(content)}</text>"
    )


def _slot_texts(symbol: Symbol, texts: Mapping[str, str] | None, muted: str | None) -> list[str]:
    """Render the strings of `texts` in module units, one tag per slot in id order (D63)."""
    if texts is None:
        return []
    fill = "#000" if muted is None else muted
    tags = []
    for slot in _slots_by_id(symbol):
        content = texts.get(slot.id, "")
        along_height = replace(slot, box=(slot.box[1], slot.box[0])) if slot.turn else slot
        size = _sample_size(along_height, content)
        if size > 0:
            anchor, east, south = slot_align(slot)
            lines = content.split("\n")
            for line, shift in zip(lines, stack_shifts(slot, len(lines)), strict=True):
                across = (east + shift, south) if slot.turn else (east, south + shift)
                at = (
                    _num(slot.position.x + across[0] * _CAP_HEIGHT * size),
                    _num(slot.position.y + across[1] * _CAP_HEIGHT * size),
                )
                tags.append(
                    slot_text_tag(
                        at,
                        _num(size),
                        anchor=anchor,
                        fill=fill,
                        family='"sans-serif"',
                        content=line,
                        turn=slot.turn,
                    )
                )
    return tags


def _slot(slot: Slot) -> list[str]:
    """Render a slot box, translucent, with its id just above it."""
    box = slot_box(slot)
    at = Point(box.min.x, box.min.y - _SLOT_FONT / 3)
    label = _label("slot-id", at, _SLOT_FONT, anchor="start", colour=_SLOT_COLOUR, content=slot.id)
    return [_rect(box, "slot-box", _SLOT_STYLE), label]


def _anchor(anchor: Anchor) -> list[str]:
    """Render an anchor: a diamond on its position and its id beside it, along its direction."""
    x, y, r = _num(anchor.position.x), _num(anchor.position.y), _ANCHOR_HALF
    left, right = _num(anchor.position.x - r), _num(anchor.position.x + r)
    top, bottom = _num(anchor.position.y - r), _num(anchor.position.y + r)
    marker = (
        f'<path class="anchor" d="M {left} {y} L {x} {top} L {right} {y} L {x} {bottom} Z" '
        f'fill="{_ANCHOR_COLOUR}" stroke="none"/>'
    )
    label = _centred_label(
        "anchor-id", _anchor_label_at(anchor), _ANCHOR_FONT, _ANCHOR_COLOUR, anchor.id
    )
    return [marker, label]


def _reach(here: float, low: float, high: float, step: int) -> float:
    """Return where a lane stops on one axis: the view edge it runs towards, or where it is."""
    if step > 0:
        return high
    return low if step < 0 else here


def _lane(port: Port, view: tuple[float, float, float, float]) -> str:
    """Render the wire lane of a port: 0.5 M wide, from the port along its direction to the edge."""
    x, y, w, h = view
    start = _lane_start(port)
    d, p = port.direction, port.position
    far = Point(_reach(p.x, x, x + w, d.dx), _reach(p.y, y, y + h, d.dy))
    return _rect(_union([start, Box(far, far)]), "lane", _LANE_STYLE)


def _port(port: Port) -> list[str]:
    """Render a port marker and its id label, one module out along the port direction."""
    p = port.position
    marker = (
        f'<circle class="port" cx="{_num(p.x)}" cy="{_num(p.y)}" r="0.2" fill="{_PORT_COLOUR}" '
        'stroke="none"/>'
    )
    label = _centred_label("port-id", _label_at(port), _PORT_FONT, _PORT_COLOUR, port.id)
    return [marker, label]


def _grid(view: tuple[float, float, float, float]) -> list[str]:
    """Return a dot at every whole module inside the view.

    A view that is not finite, or that holds more than 10 000 dots, gets no grid (D32): only a
    hand-built symbol reaches either, and a dot per module of it would not end.
    """
    x, y, w, h = view
    if not all(math.isfinite(v) for v in (x, y, x + w, y + h)):
        return []
    x0, x1, y0, y1 = math.ceil(x), math.floor(x + w), math.ceil(y), math.floor(y + h)
    if max(0, x1 - x0 + 1) * max(0, y1 - y0 + 1) > _MAX_GRID_DOTS:
        return []
    return [
        f'<circle class="grid" cx="{gx}" cy="{gy}" r="0.06" fill="#888" stroke="none"/>'
        for gy in range(y0, y1 + 1)
        for gx in range(x0, x1 + 1)
    ]


def _annotation(symbol: Symbol, view: tuple[float, float, float, float]) -> list[str]:
    """Return the annotation group (D33), in drawing order.

    The grid, the body box, the keep-out box, every slot box with its id, every anchor, the wire
    lane of every port, then every port marker with its id.
    """
    lines = ['<g class="annotation">', *_grid(view)]
    lines.append(_rect(body_box(symbol), "body-box", _BODY_STYLE))
    lines.append(_rect(keepout_box(symbol), "keepout-box", _KEEPOUT_STYLE))
    for slot in _slots_by_id(symbol):
        lines.extend(_slot(slot))
    for anchor in symbol.anchors:
        lines.extend(_anchor(anchor))
    lines.extend(_lane(port, view) for port in symbol.ports)
    for port in symbol.ports:
        lines.extend(_port(port))
    lines.append("</g>")
    return lines


def _extent(symbol: Symbol, sampled: Sequence[tuple[Slot, str, float]], *, annotate: bool) -> Box:
    """Return what the view must hold, before the margin.

    Plain: the body box and the slot boxes of the sample texts. Annotated: the keep-out box and
    everything the annotations draw outside it (`_annotation_boxes`).
    """
    boxes = [keepout_box(symbol) if annotate else body_box(symbol)]
    if symbol.body is not None:
        boxes.append(elements_box(symbol.elements))
    boxes.extend(slot_box(slot) for slot, _, _ in sampled)
    if annotate:
        boxes.extend(_annotation_boxes(symbol))
    return _union(boxes)


def to_svg(
    symbol: Symbol,
    *,
    module_mm: float = DEFAULT_MODULE_MM,
    annotate: bool = False,
    texts: Mapping[str, str] | None = None,
    tint: str | None = None,
) -> str:
    """Render a symbol as an SVG document.

    The viewBox is in module units, the extent grown by a margin of 1 on every side; width and
    height are the viewBox size times module_mm, in mm. Plain, the extent is the body box; with
    annotate it is the keep-out box, every port label box, every anchor and its label, every slot
    label and the start of every lane, so no annotation is clipped. The elements are drawn first,
    then the annotations, then the sample texts. The output is deterministic.

    Args:
        symbol: The symbol to render.
        module_mm: Millimetres per module unit.
        annotate: Draw the grid, the body and keep-out boxes, the slot boxes, the anchors and the
            ports with their ids and wire lanes.
        texts: Sample text per slot id. Each is drawn upright in its slot box (class
            `sample-text`) in the largest font of at most 1 M that fits the box; an id that is
            not a slot of the symbol is ignored. Drawn in both modes.
        tint: Fill colour of the tinted closed polylines: `#rgb`, `#rrggbb` or a colour name.
            None draws them unfilled. Checked even when no element is tinted.

    Returns:
        The SVG text, ending with a single newline.

    Raises:
        InvalidValueError: The tint is not a hex colour or a colour name.
    """
    check_tint(tint)
    sampled = _sampled(symbol, texts or {})
    extent = _extent(symbol, sampled, annotate=annotate)
    view = (
        extent.min.x - _MARGIN,
        extent.min.y - _MARGIN,
        extent.width + 2 * _MARGIN,
        extent.height + 2 * _MARGIN,
    )
    root = (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{_num(view[2] * module_mm)}mm" height="{_num(view[3] * module_mm)}mm" '
        f'viewBox="{" ".join(_num(v) for v in view)}">'
    )
    lines = [
        root,
        f"<title>{_content(symbol.name)}</title>",
        _GROUP_OPEN,
        *(_element(e, tint) for e in symbol.elements),
        "</g>",
    ]
    if annotate:
        lines.extend(_annotation(symbol, view))
    if sampled:
        lines.extend(['<g class="samples">', *(_sample_text(*s) for s in sampled), "</g>"])
    lines.append("</svg>")
    return "\n".join(lines) + "\n"


def to_fragment(
    symbol: Symbol,
    *,
    tint: str | None = None,
    muted: str | None = None,
    texts: Mapping[str, str] | None = None,
    required_slots: Sequence[str] = (),
) -> str:
    """Render a symbol as a placeable SVG fragment: a `<g>` of its plain elements only.

    For embedding one placed symbol inside a larger document the caller assembles. The caller
    wraps the result in its own `<g transform="...">` to position, orient and scale it; this
    function applies none of its own. No title and no annotations. Elements are drawn exactly as
    in `to_svg`'s plain mode, in module units. The strings in `texts` follow them (D63).

    Args:
        symbol: The symbol to render, already oriented and repeated by the caller (via
            `orient`/`repeat`), exactly as `to_svg` expects its own `symbol` argument.
        tint: Fill colour of the tinted closed polylines, as in `to_svg`.
        muted: The colour a muted symbol is drawn in, or None. Muted draws every stroke, every
            text and every solid or tint fill in that colour, and every line style as a dash and
            a gap each as long as the normal stroke width. An unfilled shape stays unfilled.
        texts: The string to draw in each slot, by slot id, or None to draw none. A slot without
            a string, or with an empty one, draws nothing. A string is aligned by the slot side
            (E start, W end, N and S middle, as the sample texts of `to_svg`), sized to fit the
            slot box (at most 1 M), black or in the muted colour, with no class. It is never
            wrapped.
        required_slots: The slots the symbol must have a string for, shaped as `lint`'s argument
            (`marking.<port>` means one per port). Checked only when `texts` is given; an empty
            string satisfies it. The default checks nothing.

    Returns:
        The `<g>...</g>` fragment text, ending with a single newline.

    Raises:
        UnknownNameError: A key of `texts` is not a slot id of the symbol; the key names it. Checked
            before anything is drawn, also for an empty string.
        InvalidValueError: The tint or the muted colour is not a hex colour or a colour name, or
            `texts` is given and misses a required slot; the message names it and the symbol.
    """
    check_tint(tint)
    check_colour("muted", muted)
    check_texts(symbol, texts, required_slots)
    lines = [
        group_open(muted),
        *(_element(e, tint, muted) for e in symbol.elements),
        *_slot_texts(symbol, texts, muted),
        "</g>",
    ]
    return "\n".join(lines) + "\n"
