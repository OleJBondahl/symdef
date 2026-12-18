"""The symbol data model: frozen values, deliberately without validation."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Literal

from symdef.errors import UnknownSymbolError
from symdef.font import FontMetrics
from symdef.geometry import Box, Direction, Element, Orientation, Point, Style, Weight
from symdef.units import DEFAULT_GRID, Grid


class Status(Enum):
    """Whether a symbol's geometry was checked against the standard's own drawing."""

    UNVERIFIED = "unverified"
    VERIFIED = "verified"


class SymbolKind(Enum):
    """Whether a symbol is placeable on its own or exists to be used as a part."""

    SYMBOL = "symbol"
    ELEMENT = "element"
    QUALIFIER = "qualifier"


class Severity(Enum):
    """How serious a finding is; a data repo gate rejects both."""

    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True, slots=True)
class Port:
    """A connection point on a symbol; the id is the only pin identity.

    Attributes:
        position: Where a wire meets the symbol, in module units.
        direction: The outward normal: the side of the body box the port sits on.
        description: Free text, empty if none.
        pattern: True when the port stands for n ports repeated along its edge at the wire pitch;
            `pattern_ports` expands it.
    """

    id: str
    position: Point
    direction: Direction
    description: str = ""
    pattern: bool = False


@dataclass(frozen=True, slots=True)
class Node:
    """Ports that are the same electrical point inside the symbol.

    Attributes:
        ports: Port ids.
        potential: A word from the symbol set's `potentials` for the fixed potential the node
            stands for, or None for an ordinary node.
    """

    ports: tuple[str, ...]
    potential: str | None = None


@dataclass(frozen=True, slots=True)
class Path:
    """A two-terminal relation between the ports of two different nodes.

    Attributes:
        from_port: Id of the port at one end.
        to_port: Id of the port at the other end.
        kind: A word from the symbol set's `path_kinds`: the meaning of the relation.
        through: Whether this is the symbol's through path, the one `repeat` requires and
            keeps on pole 1 only.
    """

    from_port: str
    to_port: str
    kind: str
    through: bool = False


@dataclass(frozen=True, slots=True)
class Anchor:
    """An attachment point for composition.

    Attributes:
        position: In module units.
        direction: The way the anchor faces; two anchors join when they face each other.
    """

    id: str
    position: Point
    direction: Direction


class Centre(Enum):
    """The slot side `C`: the text centres on the slot point, along and across its reading line.

    It is not a `Direction`: a slot side says where text sits, a port side says where a wire
    leaves, and keeping `C` out of `Direction` means a port can never be `C`.
    """

    C = "C"


class Corner(Enum):
    """A slot side that grows to a corner, both ways from `position`, the opposite corner.

    The value is the unit vector of the growth, in SVG axes: `SE` grows east and south, so its
    `position` is the box's north-west corner. It is not a `Direction`, so a port can never be one.
    """

    NE = (1, -1)
    SE = (1, 1)
    SW = (-1, 1)
    NW = (-1, -1)

    @property
    def dx(self) -> int:
        """Horizontal component of the growth: 1 east, -1 west."""
        return self.value[0]

    @property
    def dy(self) -> int:
        """Vertical component of the growth: 1 south, -1 north."""
        return self.value[1]

    @property
    def horizontal(self) -> Direction:
        """The east or west half of the corner."""
        return Direction.E if self.dx > 0 else Direction.W

    @property
    def vertical(self) -> Direction:
        """The south or north half of the corner."""
        return Direction.S if self.dy > 0 else Direction.N


type SlotSide = Direction | Centre | Corner


@dataclass(frozen=True, slots=True)
class Slot:
    """Room reserved for text the consumer draws; `box` is (width, height).

    Attributes:
        position: The point the box grows from, in module units.
        side: The direction the box grows towards from `position`, `Centre.C` for a box centred
            on it, or a `Corner` for a box that grows both ways from its opposite corner; see
            `slot_box`.
        box: Width and height in module units, never rotated: the footprint as drawn.
        turn: True when a string in the slot is drawn turned, reading bottom-up, along the height
            of `box`. It is fixed to the page: `orient` never changes it.
    """

    id: str
    position: Point
    side: SlotSide
    box: tuple[float, float]
    turn: bool = False


@dataclass(frozen=True, slots=True)
class Stretch:
    """A cut line across the body: `stretch` moves every point beyond it.

    Attributes:
        axis: The axis the symbol grows along.
        at: The cut's coordinate on that axis, in module units.
        weight: The cut's share of the growth against the other cuts on its axis; positive.
    """

    axis: Literal["x", "y"]
    at: float
    weight: float = 1


@dataclass(frozen=True, slots=True)
class Reference:
    """Where a symbol is defined in its standard."""

    standard: str
    number: str
    edition: str | None = None
    form: str | None = None


@dataclass(frozen=True, slots=True)
class Allow:
    """A lint exemption with its reason."""

    rule: str
    reason: str


@dataclass(frozen=True, slots=True)
class Symbol:
    """A symbol definition, not a placement: it has no label, tag or position.

    Attributes:
        name: The symbol's name.
        reference: Where the standard defines it.
        elements: The drawing, in module units.
        pole_pitch: Spacing between poles for `repeat`, in module units; None means 4.
        stretch: Cut lines for `stretch`, one or more per axis.
        lint_allow: Lint exemptions the symbol claims.
        body: A declared body box in module units, or None for the element extent (D98).
        keepout: A declared keep-out box in module units, or None for the body and slot boxes.
        follower: The indices into `elements` that `repeat` draws on every pole after the first, or
            None for the whole symbol on every pole (D148).
    """

    name: str
    kind: SymbolKind
    status: Status
    reference: Reference
    elements: tuple[Element, ...]
    ports: tuple[Port, ...] = ()
    nodes: tuple[Node, ...] = ()
    paths: tuple[Path, ...] = ()
    anchors: tuple[Anchor, ...] = ()
    slots: tuple[Slot, ...] = ()
    pole_pitch: int | None = None
    lint_allow: tuple[Allow, ...] = ()
    stretch: tuple[Stretch, ...] = ()
    body: Box | None = None
    keepout: Box | None = None
    follower: tuple[int, ...] | None = None


@dataclass(frozen=True, slots=True)
class Finding:
    """One lint or load problem.

    Attributes:
        rule: The id of the rule that reported it.
        message: Human-readable text.
        location: Where it is, such as `elements[2]` or `slots.tag`, or None if it is about the
            whole symbol.
        orientation: The orientation it was found in, or None if the rule does not depend on
            orientation.
    """

    rule: str
    severity: Severity
    message: str
    location: str | None = None
    orientation: Orientation | None = None


@dataclass(frozen=True, slots=True)
class Vocabulary:
    """The words a symbol set declares in `library.toml [vocabulary]`; empty lists by default."""

    path_kinds: tuple[str, ...] = ()
    potentials: tuple[str, ...] = ()
    links: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class WireStyle:
    """A named line style for `wire`: one `[[wire]]` table of `library.toml`, or a bundle entry.

    Attributes:
        id: The name a caller passes to `wire`.
        weight: The line weight of the wire.
        style: Whether the wire is solid or dashed.
    """

    id: str
    weight: Weight
    style: Style


def _frozen_dash(dash: Mapping[str, Sequence[float]]) -> Mapping[str, tuple[float, ...]]:
    """Return the dash patterns as a read-only mapping of tuples."""
    return MappingProxyType({name: tuple(pattern) for name, pattern in dash.items()})


@dataclass(frozen=True, slots=True)
class LibraryConfig:
    """The standard-specific settings from `library.toml`.

    `required_slots` is `[rules] required_slots`: slot ids every `kind = "symbol"` file carries,
    where `marking.<port>` stands for one slot per port. `wires` is the `[[wire]]` tables. `font`
    (keyword-only, required) is the `[font]` table; `grid` is the `[grid]` table,
    or today's grid (2.5 mm, 8 divisions) when it declares none. `lines` is the `[lines]` table and
    `dash` the `[dash]` table.
    `font_files` is the (regular, bold) paths of the `[font]` files form, relative to the folder
    holding `library.toml`, `font_name` its name and `font_heights` its `heights`; then `font`
    is an unmeasured placeholder (one unit per em, empty tables) until the files are read.
    `port_format` (keyword-only, required: D127) is the top-level key naming a repeated pole's
    port id, the value a part's `repeat` passes to the function (D123).
    """

    standard: str
    title: str
    number_pattern: str
    package: str = ""
    vocabulary: Vocabulary = Vocabulary()
    required_slots: tuple[str, ...] = ()
    wires: tuple[WireStyle, ...] = ()
    grid: Grid = DEFAULT_GRID
    lines: Mapping[Weight, float] = MappingProxyType({})
    dash: Mapping[str, tuple[float, ...]] = MappingProxyType({})
    font_files: tuple[str, str] | None = None
    font_name: str = ""
    font_heights: Mapping[str, float] = MappingProxyType({})
    font_text_block: str = "cap"
    font: FontMetrics = field(kw_only=True)
    port_format: str = field(kw_only=True)

    def __post_init__(self) -> None:
        """Copy `lines`, `dash` and `font_heights` into read-only mappings."""
        object.__setattr__(self, "lines", MappingProxyType(dict(self.lines)))
        object.__setattr__(self, "dash", _frozen_dash(self.dash))
        object.__setattr__(self, "font_heights", MappingProxyType(dict(self.font_heights)))


@dataclass(frozen=True, slots=True)
class Library:
    """The symbols of one standard, keyed by reference number.

    Iterating yields the symbols sorted by reference number; `len` is their count. `font` is the
    metrics text is measured with (keyword-only, required: D124); `grid` is the
    drawing grid; `lines` is the stroke width in millimetres of each `Weight`, empty when the
    library declares none; `dash` is the named dash patterns in millimetres, empty when none;
    `port_format` is the template of a repeated pole's port id (keyword-only, required: D123, D127).
    """

    standard: str
    title: str
    number_pattern: str
    symbols: Mapping[str, Symbol]
    vocabulary: Vocabulary = Vocabulary()
    required_slots: tuple[str, ...] = ()
    wires: tuple[WireStyle, ...] = ()
    grid: Grid = DEFAULT_GRID
    lines: Mapping[Weight, float] = MappingProxyType({})
    dash: Mapping[str, tuple[float, ...]] = MappingProxyType({})
    font: FontMetrics = field(kw_only=True)
    port_format: str = field(kw_only=True)

    def __post_init__(self) -> None:
        """Copy `lines` and `dash` into read-only mappings."""
        object.__setattr__(self, "lines", MappingProxyType(dict(self.lines)))
        object.__setattr__(self, "dash", _frozen_dash(self.dash))

    def with_settings(
        self,
        *,
        module_mm: float | None = None,
        font: tuple[bytes, bytes] | None = None,
        heights: Mapping[str, float] | None = None,
        lines: Mapping[Weight, float] | None = None,
        dash: Mapping[str, Sequence[float]] | None = None,
    ) -> Library:
        """Return this library with a validated replace of its grid module, font, heights, lines.

        `dash` replaces the whole `[dash]` table, in millimetres.

        See `symdef.settings.with_settings`; `font` is the bytes of a regular and a bold TTF.

        Raises:
            InvalidValueError: If a value is unusable or a symbol's text is too large afterwards.
        """
        from symdef.settings import with_settings  # deferred: settings imports this module

        return with_settings(
            self, module_mm=module_mm, font=font, heights=heights, lines=lines, dash=dash
        )

    def get(self, number: str) -> Symbol:
        """Return the symbol with this reference number.

        Raises:
            UnknownSymbolError: If the library has no such symbol.
        """
        try:
            return self.symbols[number]
        except KeyError:
            msg = f"no symbol {number!r} in {self.standard}"
            raise UnknownSymbolError(msg) from None

    def __iter__(self) -> Iterator[Symbol]:
        """Yield the symbols sorted by reference number."""
        return (self.symbols[number] for number in sorted(self.symbols))

    def __len__(self) -> int:
        """Return the number of symbols."""
        return len(self.symbols)


def nodes_of(symbol: Symbol) -> tuple[Node, ...]:
    """Return every node of a symbol: the declared ones, then one per port in no declared node.

    Ports named twice, or named by a node but absent from `ports`, are kept as declared; the
    linter reports them.
    """
    listed = {port_id for node in symbol.nodes for port_id in node.ports}
    alone = tuple(Node((port.id,)) for port in symbol.ports if port.id not in listed)
    return (*symbol.nodes, *alone)


def follower_after(symbol: Symbol, origin: Sequence[int]) -> tuple[int, ...] | None:
    """Return the follower indices for new elements; `origin[i]` is the old index of new element i.

    An element that came from a followed one is followed; None stays None.
    """
    if symbol.follower is None:
        return None
    return tuple(i for i, old in enumerate(origin) if old in symbol.follower)
