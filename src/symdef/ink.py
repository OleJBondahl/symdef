"""`read_ink`: the ink of a page written in symdef's own SVG subset, in sheet millimetres (D147)."""

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise

from symdef.errors import InvalidValueError
from symdef.geometry import Point
from symdef.slottext import Anchor

_NUMBER = r"(-?\d+(?:\.\d+)?)"
_TRANSLATE = re.compile(rf"translate\({_NUMBER} {_NUMBER}\)")
_ROTATE = re.compile(rf"rotate\({_NUMBER} {_NUMBER} {_NUMBER}\)")
_QUARTERS = {-90: 1, 180: 2, -180: 2, 90: 3}
_ANCHORS = ("start", "middle", "end")
_DRAWN = ("line", "polyline", "polygon", "rect", "circle", "path", "text")
_START_TOKENS = 3
_ARC_TOKENS = 8


@dataclass(frozen=True, slots=True)
class InkArc:
    """One `A` of a path: the arc from `start` to `end` of this `radius`."""

    start: Point
    end: Point
    radius: float


@dataclass(frozen=True, slots=True)
class InkCircle:
    """One `<circle>`."""

    centre: Point
    radius: float


@dataclass(frozen=True, slots=True)
class InkText:
    """One `<text>`: its baseline `point`, `anchor`, font `size`, `string` and `turn`."""

    point: Point
    anchor: Anchor
    size: float
    string: str
    turn: bool


@dataclass(frozen=True, slots=True)
class Ink:
    """The ink of a page in document order: wire and body segments, arcs, circles and texts."""

    segments: tuple[tuple[Point, Point], ...]
    arcs: tuple[InkArc, ...]
    circles: tuple[InkCircle, ...]
    texts: tuple[InkText, ...]
    groups: tuple[InkGroup, ...] = ()


@dataclass(frozen=True, slots=True)
class InkGroup:
    """One `<g>` with a class: `ident`, `classes`, `data` pairs as written, and its own `ink`."""

    ident: str
    classes: str
    data: tuple[tuple[str, str], ...]
    ink: Ink


type _Item = tuple[Point, Point] | InkArc | InkCircle | InkText


@dataclass(frozen=True, slots=True)
class _Move:
    """`p -> R^quarters p + (dx, dy)`, R a quarter turn counter-clockwise on screen."""

    quarters: int
    dx: float
    dy: float

    def turn(self, x: float, y: float) -> tuple[float, float]:
        for _ in range(self.quarters):
            x, y = y, -x
        return x, y

    def point(self, x: float, y: float) -> Point:
        tx, ty = self.turn(x, y)
        return Point(tx + self.dx, ty + self.dy)

    def inside(self, child: _Move) -> _Move:
        """Return the move that does `child` first, then this one."""
        x, y = self.turn(child.dx, child.dy)
        return _Move((self.quarters + child.quarters) % 4, x + self.dx, y + self.dy)


def _move(transform: str | None) -> _Move:
    if transform is None:
        return _Move(0, 0.0, 0.0)
    if found := _TRANSLATE.fullmatch(transform):
        return _Move(0, float(found[1]), float(found[2]))
    if (found := _ROTATE.fullmatch(transform)) and float(found[1]) in _QUARTERS:
        cx, cy = float(found[2]), float(found[3])
        quarters = _Move(_QUARTERS[int(float(found[1]))], 0.0, 0.0)
        x, y = quarters.turn(cx, cy)
        return _Move(quarters.quarters, cx - x, cy - y)
    msg = (
        f"read_ink: transform {transform!r} is outside the subset; "
        "write only translate(x y) and rotate(a quarter turn, cx, cy) as symdef does"
    )
    raise InvalidValueError(msg)


def _floats(element: ET.Element, *names: str) -> list[float]:
    return [float(element.get(name, "0")) for name in names]


def _path(d: str, at: _Move) -> list[InkArc]:
    tokens = d.split()
    if tokens[:1] != ["M"] or len(tokens) % _ARC_TOKENS != _START_TOKENS:
        msg = f"read_ink: path {d!r} is outside the subset; only `M x y` then `A r r 0 f s x y`"
        raise InvalidValueError(msg)
    here = at.point(float(tokens[1]), float(tokens[2]))
    arcs = []
    for i in range(_START_TOKENS, len(tokens), _ARC_TOKENS):
        command, rx, ry, rotation, _, _, x, y = tokens[i : i + _ARC_TOKENS]
        if command != "A" or rx != ry or float(rotation) != 0:
            msg = f"read_ink: path {d!r} has a {command} the subset has no arc for; use `A r r 0`"
            raise InvalidValueError(msg)
        end = at.point(float(x), float(y))
        arcs.append(InkArc(here, end, float(rx)))
        here = end
    return arcs


def _text(node: ET.Element, at: _Move) -> InkText:
    x, y, size = _floats(node, "x", "y", "font-size")
    anchor = node.get("text-anchor", "start")
    if anchor not in _ANCHORS:
        msg = f"read_ink: text-anchor {anchor!r} is outside start, middle and end"
        raise InvalidValueError(msg)
    if at.quarters not in (0, 1):
        msg = "read_ink: a text turned other than -90 degrees in all is outside the subset"
        raise InvalidValueError(msg)
    return InkText(at.point(x, y), anchor, size, node.text or "", at.quarters == 1)


def _outline(name: str, node: ET.Element, at: _Move) -> list[Point]:
    """Return the points of a polyline, polygon or rect; all but a polyline close on the first."""
    if name == "rect":
        x, y, w, h = _floats(node, "x", "y", "width", "height")
        corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    else:
        corners = [tuple(map(float, p.split(","))) for p in (node.get("points") or "").split()]
    points = [at.point(cx, cy) for cx, cy in corners]
    return points + points[:1] if name != "polyline" else points


def _drawn(name: str, node: ET.Element, at: _Move) -> list[_Item]:
    """Return what one element draws, in the sheet's frame."""
    match name:
        case "line":
            x1, y1, x2, y2 = _floats(node, "x1", "y1", "x2", "y2")
            return [(at.point(x1, y1), at.point(x2, y2))]
        case "polyline" | "polygon" | "rect":
            return list(pairwise(_outline(name, node, at)))
        case "circle":
            cx, cy, r = _floats(node, "cx", "cy", "r")
            return [InkCircle(at.point(cx, cy), r)]
        case "path":
            return list(_path(node.get("d") or "", at))
        case "text":
            return [_text(node, at)]
    return []


def _walk(
    node: ET.Element, outer: _Move, groups: list[ET.Element], owner: int | None
) -> Iterator[tuple[int | None, _Item]]:
    """Yield each item with the index of its group in `groups`, filled as the walk goes."""
    name = node.tag.rpartition("}")[2]
    if name not in ("svg", "g", "title", *_DRAWN):
        names = " ".join(("svg", "g", "title", *_DRAWN))
        msg = f"read_ink: element <{name}> is outside the subset of {names}"
        raise InvalidValueError(msg)
    at = outer.inside(_move(node.get("transform")))
    if name == "g" and node.get("class"):
        owner = len(groups)
        groups.append(node)
    yield from ((owner, item) for item in _drawn(name, node, at))
    for child in node:
        yield from _walk(child, at, groups, owner)


def _ink(items: list[_Item], groups: tuple[InkGroup, ...] = ()) -> Ink:
    return Ink(
        tuple(i for i in items if isinstance(i, tuple)),
        tuple(i for i in items if isinstance(i, InkArc)),
        tuple(i for i in items if isinstance(i, InkCircle)),
        tuple(i for i in items if isinstance(i, InkText)),
        groups,
    )


def _group(node: ET.Element, items: list[_Item]) -> InkGroup:
    data = tuple((k[5:], v) for k, v in node.attrib.items() if k.startswith("data-"))
    return InkGroup(node.get("id", ""), node.get("class", ""), data, _ink(items))


def read_ink(svg: str) -> Ink:
    """Return the ink of `svg`, a page in the subset symdef writes, in the sheet's millimetres.

    The elements are `svg`, `g`, `title` (ignored), `text`, `line`, `polyline`, `polygon`, `rect`,
    `circle` and `path`; a path holds `M` and `A` only; a transform is one `translate(x y)` or one
    `rotate(a cx cy)` of a quarter turn. Anything else raises `InvalidValueError`, so a change in
    what symdef writes cannot pass unseen. A polygon adds its closing segment; a rect is four
    segments, top-left, top-right, bottom-right, bottom-left and back; a text keeps its own
    anchor, size and string, and `turn` when it is rotated -90 in all. `groups` lists each `g`
    with a class, holding the ink whose nearest such group it is. Nothing is
    measured: `text_ink_box` gives a text's box. Raises `InvalidValueError` for text that is not
    XML, a root that is not `svg`, and anything outside the subset.
    """
    try:
        root = ET.fromstring(svg)  # noqa: S314 - symdef's own output, read as a string
    except ET.ParseError as error:
        msg = f"read_ink: the page is not XML ({error}); pass the SVG text symdef wrote"
        raise InvalidValueError(msg) from error
    if root.tag.rpartition("}")[2] != "svg":
        msg = f"read_ink: the root is <{root.tag}>, not an svg; pass a whole page"
        raise InvalidValueError(msg)
    nodes: list[ET.Element] = []
    items = list(_walk(root, _Move(0, 0.0, 0.0), nodes, None))
    own: list[list[_Item]] = [[] for _ in nodes]
    for owner, item in items:
        if owner is not None:
            own[owner].append(item)
    return _ink([item for _, item in items], tuple(map(_group, nodes, own, strict=True)))
