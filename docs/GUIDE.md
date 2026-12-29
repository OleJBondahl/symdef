# Guide to symdef

For someone writing a symbol set or consuming the toolkit. It assumes no standard: your set names its own
words and rules. The examples use one set of Example set symbols, because that is what the test fixtures hold.
New here? Start with the [tutorial](TUTORIAL.md). The binding spec is
[SYMBOL_INTERFACE.html](../src/symdef/docs/SYMBOL_INTERFACE.html) (the "spec" below):
this guide names the concepts and the calls, and the spec has the exact definitions. Where the
spec was silent, the choice is a numbered entry in [DECISIONS.md](DECISIONS.md) (D1, D2, ...).

## Concepts

- **Symbol.** A definition, not a placement: no tag, terminal number, position or orientation.
  Those belong to the drawing program that places it. `Symbol` is a frozen dataclass; `orient`,
  `translate` and `repeat` return new ones. Spec sections 2 and 4.
- **Port.** A place where a wire may attach, with an id, a position and a direction. Ids are
  roles (`in`, `out`, `anode`), never terminal markings such as `13` or `A1`. Spec sections 3
  and 4.
- **Node.** A set of ports that are one electrical point. A port in no declared node gets a node
  of its own (`nodes_of`, in `model.py`). Spec section 5.
- **Path.** A typed link between two ports (`from`, `to`, a `kind` word and `through`). The kind is a string
  from your set's `[vocabulary]`, such as `switch_open` in the example fixtures. Paths are the function as data,
  so a consumer can read connectivity without knowing any symbol. Spec section 5.
- **Slot.** A box the symbol reserves for text: the `tag` and one `marking.<port>` per port. The
  box grows from the slot point towards its `side`. Spec section 6; `slot_box` returns it.
- **Anchor.** A named point with a direction where another symbol can attach, used by composites.
  Spec sections 4 and 7.
- **Composite.** A symbol made of `parts`, each a reference to another symbol, attached by
  anchor. It copies no coordinates and inherits ports, slots and elements from its parts (D20).
  Spec section 7.
- **Repeat.** `repeat(symbol, n, *, port_format)` makes an n-pole symbol from a one-pole one,
  stepping by `pole_pitch`. The result is an ordinary symbol; `port_format` is the caller's
  template of a pole's port id, with the fields `{k}` and `{port}` (`"{k}.{port}"` gives `1.in`
  and `3.out`). It is required: symdef keeps no spelling of a pole prefix (D16, D121).
  In a part file the data op is `repeat = 3`; it takes the format from the library-wide top-level
  key `port_format = "{k}.{port}"` of `library.toml` (D123), which `Library.port_format` carries (and the bundle with it) for every caller of `repeat`, `table`, `fitted_table`, `pattern_ports` and `pole_port`, and a library that uses `repeat`
  without the key fails to load, the message naming the key. Spec section 7.
- **Follower.** A device with one operating element draws that element once and the switching
  contact on every pole. A composite sets `follower = "contact"`, the `as` id of the part that is
  one pole; the build resolves it to `Symbol.follower`, the indices of that part's elements.
  `repeat` then draws pole 1 whole and each later pole with those elements only; ports, nodes,
  paths and marking slots repeat as before, and the result has no follower. A `link` anchor
  still draws the dash from pole 1 to the last pole. A part's own follower is not inherited,
  and `table` and `repeat` results have none (D148).

  ```toml
  parts = [
    { as = "contact",  use = "make-contact" },
    { as = "actuator", use = "operated-by-pushing", attach = "link", to = "contact.link", length = 2, via = "mechanical_link" },
  ]
  follower = "contact"
  ```

  `repeat(push_button, 3, port_format="{k}.{port}")` then holds one actuator and three contacts.
  Declare a `pole_pitch` wide enough for the whole symbol, as for any repeat.

Units are modules (1 M = `DEFAULT_MODULE_MM`, 2.5 mm) on a drawing grid of `GRID_DIVISION` (0.125) M,
which `[grid]` in `library.toml` may change (see Measuring text and the grid); wires run on a 1 M grid. The wiring contract is linted in all 8 orientations (`Orientation`).

## Layout of a symbol set

```
library.toml          standard, title, number_pattern, font, package (optional), vocabulary, rules
symbols/<number>.toml one file per symbol; the file stem is the reference number
build/                generated: resolved JSON, SVGs, a gallery README
src/<package>/bundle.json   generated: every symbol, resolved
```

`symdef init DIR` writes a starter set, `symdef build DIR` writes the generated files, and
`symdef check DIR` runs every gate a set needs (D48). Exit code 0 is done, 1 is problems found.

`library.toml` of the test fixture (`tests/fixtures/guide/`):

```toml
#:schema https://olejbondahl.github.io/symdef/symbol.schema.json
standard = "Example set"
title = "Example set symbols"
number_pattern = '^[a-z][a-z0-9]*(-[a-z0-9]+)*$'
port_format = "{k}.{port}"

[font]
name = "Neutral"
units_per_em = 1000
cap_height = 720
ascent = 900
descent = 200

[font.advances.normal]

[font.advances.thick]

[font.default_advance]
normal = 600
thick = 600

[vocabulary]
path_kinds = ["conductor", "switch_open", "switch_closed", "impedance", "source", "diode"]
potentials = ["earth", "protective_earth", "functional_earth", "frame"]
links = ["mechanical_link"]

[rules]
required_slots = ["tag", "marking.<port>"]
```

`[vocabulary]` lists the words a symbol may use as a path kind, a node potential or a `via` link.
The toolkit has no built-in list. A word not listed fails the load with the word, the file and the
line (D46). `required_slots` lists the slot ids every symbol must carry; `marking.<port>` means one per port.
Both tables are strict: an unknown key is a finding. The `#:schema` line lets an editor check the file as you type.

`src/<package>` is the standard lowercased with only letters and digits (`Example set` gives
`exampleset`). An optional `package = "name"` line in `library.toml` names the folder instead (D45).

A reference number must be a file stem: letters, digits, `_` and `-` in parts joined by single
dots (D31). A set holds data only; the toolkit and its gates come from this package.

## Defining a symbol

This is `symbols/make-contact.toml` of the same fixture, a make contact:

```toml
schema = 1
name = "Make contact, general symbol"
kind = "symbol"
status = "unverified"
reference = { standard = "Example set", number = "make-contact" }

ports = [
  { id = "in",  at = [0, -2], dir = "N" },
  { id = "out", at = [0, 2],  dir = "S" },
]

paths = [
  { from = "in", to = "out", kind = "switch_open", through = true },
]

anchors = [
  { id = "link", at = [-0.5, 0], dir = "W" },
]

elements = [
  { line = [[0, -2], [0, -1]] },
  { line = [[0, 2], [0, 1]] },
  { line = [[0, 1], [-1, -1]] },
]

[slots]
tag           = { at = [-1.5, 0],    side = "W", box = [6, 1] }
"marking.in"  = { at = [0.25, -1.5], side = "E", box = [1.5, 1] }
"marking.out" = { at = [0.25, 1.5],  side = "E", box = [1.5, 1] }
```

A composite lists `parts` and maps its own ports to theirs (`push-button.toml`, the push-button,
attaches an actuator to the contact's `link` anchor):

```toml
parts = [
  { as = "contact",  use = "make-contact" },
  { as = "actuator", use = "operated-by-pushing", attach = "link", to = "contact.link", length = 2, via = "mechanical_link" },
]

ports = { in = "contact.in", out = "contact.out" }
```

`src/symdef/schema/symbol.schema.json` ships in the wheel and carries the `$id`
`https://olejbondahl.github.io/symdef/symbol.schema.json`. It describes the file structurally only
(D4, D47): any string is a valid path kind there, and the declared words are a load check. The rules that need
meaning are lint rules. A line may bind to a port with `port`, and the file's `schema` integer
did not step for it (D40).

## Loading and resolving

```python
from symdef import load_library

library = load_library(root)  # root is the set's directory
contact = library.get("make-contact")  # UnknownSymbolError if absent
```

`load_library` reads `library.toml` and every `symbols/*.toml`, validates each file, resolves
composition and returns a `Library`. A `Library` has `standard`, `title`, `number_pattern`,
`symbols`, `vocabulary`, `required_slots` and `wires`; `len` and iteration work, and iteration is sorted by number. If any file has a
problem it raises `LibraryError` listing all of them, by file (D21). The pure core never raises:
problems are `Finding`s with the rule `schema` until `load_library` collects them (D3, D15).
Composite inheritance is D20; structural problems only the resolver sees are D17.
When the library has a font, `load_library` also runs `text-outside-body` over every symbol and raises `LibraryError` naming the symbol for a fixed text that leaves its body (D90).

## Linting

`lint`, `RULES`, `finding_key`, `LibraryConfig`, `build`, `check`, `init`, `write_build` and `stale_build` are
the author door: import them from `symdef.authoring`. `symdef` itself holds what a consumer uses (D84).

```python
from symdef.authoring import lint
from symdef.lint import RULES

assert len(RULES) == 37
for finding in lint(contact, library.required_slots):
    print(finding.rule, finding.severity, finding.location, finding.orientation, finding.message)
```

There are 37 rules: the spec's 33 (section 9) and four of the toolkit's own, `lead-off-port`
(D40), `stretch-cut` and `element-outside-body` (D98) and `port-pattern` (D104). `lint` takes a symbol in base orientation and your set's `required_slots`. That list is empty by default,
so no slot is required. It runs the orientation-dependent rules in all 8 itself (D6, D23, D46). It returns a tuple of `Finding`, each with `rule`, `severity` (`Severity`),
`message`, `location` (a string or `None`) and `orientation` (or `None`). They are ordered by the spec
table, then orientation, then location (D23, D34).

A symbol can exempt a rule with `lint_allow`, a list of `{ rule, reason }` (connection-point, the
connection point, exempts three). `lint` removes the findings of the named rules, and reports
`allow-unknown` and `allow-unused` for exemptions that name no rule or never fire. The rules the
resolver reports cannot be exempted (C3). The spec's push-button example fails `pitch-overflow`
as written; see C1 in DECISIONS.md.

## Building

```python
from symdef.authoring import stale_build, write_build

write_build(library, root)
assert stale_build(library, root) == ()
```

`write_build` is what `symdef build` calls after loading and linting. It writes, under the set's `root`:

```
build/resolved/<number>.json   one resolved symbol (D11, D30)
build/svg/<number>.svg         plain
build/annotated/<number>.svg   ports, anchors, slots, lanes and sample texts (D33)
build/README.md                the gallery table
src/<package>/bundle.json      every symbol, resolved
```

`<package>` is the standard normalised to lowercase letters and digits (D8): `Example set` gives
`exampleset`, and a standard with no letter or digit cannot be built (D35). Files are written as
bytes with LF endings and nothing is deleted. `stale_build` returns the files that are missing,
differ, or sit under `build/resolved`, `build/svg` or `build/annotated` without a symbol behind
them (D31). `symdef check` reports the same files as `stale-build`, so a committed build cannot go stale.
`scripts/build.py` in this repo is unrelated: it writes this package's `_version.py`.

## Serialized form

Resolved JSON has the symbol's fields with composition flattened and the `lint_allow` list kept
(D1, D11). The bundle is `{"schema": 1, "standard": ..., "symbols": {...}}` (D7). A library with wire styles adds `"wires": [...]` (D56); one with a `port_format` adds `"port_format": "..."` (D123).
`load_bundle(path)` reads a `bundle.json` back into a `Library` without the TOML sources; it
validates every symbol and requires the resolved form (D31). A package that ships a set
loads its bundle this way at import.

## Rendering

```python
from symdef import Orientation, orient, repeat, to_fragment, to_svg

breaker = orient(repeat(contact, 3, port_format=library.port_format), Orientation.R0)
svg = to_svg(breaker, annotate=True, texts={"tag": "-Q1"})
group = to_fragment(breaker)
```

`to_svg(symbol, *, module_mm=..., annotate=False, texts=None)` returns a standalone SVG document
whose viewBox is in module units. `annotate=True` adds the keep-out box, port labels, anchors,
slots and wire lanes; `texts` maps slot ids to sample text. `to_fragment(symbol)` returns a
placeable `<g>` fragment instead of a document (D39). Both are total: any input renders (D32).
`body_box`, `keepout_box` and `slot_box` give the boxes (`slots_box` the slots without the body; `ink_boxes` the drawn ink with no margin, one box for the body, one per bound lead and one per given slot text, D137; `on_grid=True` gives `GridBox` rounded outward as `measure` does, D138; `Measure.ink` is their union as `measure` returns it, without any slot reservation, D140), and `on_grid(v, tol, grid)` and `snap(v, grid)` the grid (the default grid when none is given).

`to_fragment_mm` (D52) returns the same fragment with every size in millimetres and no scale
transform. Coordinates and radii are multiplied by `module_mm`. Stroke widths come from
`weights_mm`, dash lengths from `dash_mm`, and the font size from `font_mm`, all in the caller's
millimetres. Use it when a drawing must show each size exactly as given. `to_svg` and
`to_fragment` keep their output.

Pass `library=` and leave `weights_mm` and `dash_mm` out, and the widths come from `library.lines`
and the dashes from `library.dash`, so one `with_settings` call changes every line drawn (D116):

```python
from symdef import Weight, load_library, to_fragment_mm

library = load_library(root)
thin = library.with_settings(lines={Weight.NORMAL: 0.13, Weight.THICK: 0.26, Weight.RULE: 0.1})
svg = to_fragment_mm(
    thin.get("make-contact"),
    module_mm=2.5,
    font_family="Inter",
    font_mm=2.0,
    cap_ratio=0.72,
    library=thin,
)
assert 'stroke-width="0.13"' in svg
```

A width, pattern or `cap_ratio` you pass wins over the library's; with a `library` and no `cap_ratio`, the ratio is the library font's `cap_height / units_per_em` (D142). `to_fragment` and `to_svg` keep their fixed
weights.

## Declaring the body

A symbol's body is the box its elements span, so a frame drawn as a polyline sets it. A symbol that
must be framed and still small can declare the body instead:

```toml
body = [0, -2, 6, 2]      # x0, y0, x1, y1 in M; x0 < x1 and y0 < y1
keepout = [-1, -3, 7, 3]  # optional; without it the keep-out is the body united with the leads
```

`body_box` then returns exactly the declared box, and `keepout_box` the declared `keepout` or the
body united with the bound leads. A slot is a text slot: its box never enlarges the keep-out, so a
designation hung in a corner sets no row's width; read `slot_box` for it (D101). Both turn with `orient` and `translate`. `stretch` moves a declared
edge past a cut with the cut, as it moves a line end, and reads its natural extent from the
declared body. `repeat` and `table` declare the union of their poles' or rows' boxes. A composite
whose part declares a body must declare its own, or `resolve` reports a `schema` finding.

The lint rule `element-outside-body` reports a line, polyline, circle or arc that leaves a declared
body; `text-outside-body` measures a fixed text against it. A symbol with no `body` is not checked.
The resolved JSON writes `body` and `keepout` only when set, and its `body_box` and `keepout_box`
keys always give the boxes `body_box` and `keepout_box` return.

## Stretching and tables

A symbol whose size is decided at placement time carries a cut line, `[[stretch]]` with `axis`
(`x` or `y`) and `at` (D53). `stretch(symbol, axis, length, offsets=None)` moves every point
beyond a cut: element points, ports, anchors and slot corners. A line or polyline across a cut gets
longer; a circle, arc or text across any cut raises `InvalidValueError`, and the lint rule `stretch-cut`
reports it first (D55). A cut must lie inside the body or strictly inside the box of a slot, so a slot outside the body can be cut and a declared `keepout` that holds it grows (D133). `offsets`
puts named ports, with their leads and `marking.<port>` slots, at coordinates along the axis. The
result is an ordinary symbol without that axis's stretch, so `orient` and `to_fragment` come
after it.

```python
from dataclasses import replace

from symdef import (
    Direction,
    Line,
    Orientation,
    Point,
    Polyline,
    Port,
    Reference,
    Slot,
    Status,
    Stretch,
    Symbol,
    SymbolKind,
    orient,
    stretch,
    to_fragment,
)

xs = {"1": 4, "2": 12, "3": 20, "4": 28}
card = Symbol(
    name="Card",
    kind=SymbolKind.SYMBOL,
    status=Status.UNVERIFIED,
    reference=Reference("Example set", "C00001"),
    elements=(
        Polyline((Point(0, 0), Point(32, 0), Point(32, 8), Point(0, 8)), closed=True),
        *(Line(Point(x, 8), Point(x, 10), port=k) for k, x in xs.items()),
    ),
    ports=tuple(Port(k, Point(x, 10), Direction.S) for k, x in xs.items()),
    slots=(
        Slot("tag", Point(2, 2), Direction.E, (4, 1)),
        *(Slot(f"marking.{k}", Point(x, 12), Direction.S, (3, 1)) for k, x in xs.items()),
    ),
    stretch=(Stretch("x", 16),),
)
wide = stretch(card, "x", 112, {"1": 8, "2": 40, "3": 64, "4": 104})
drawn = orient(wide, Orientation.R0)
svg = to_fragment(drawn)  # pass texts= in the SVG calls to fill the slots
```

`stretch_to_ports(symbol, axis, edge, n, *, grid=DEFAULT_GRID)` returns the `length` and
`offsets` that make `edge` carry `n` ports on the grid's wire pitch. The first `n` ports of the edge
keep their order; the first keeps its place and the rest follow a pitch apart, with the margins the
symbol declares at both ends. It reads the symbol's own cut and never gives a length below the
natural extent. A symbol with no cut on the axis, an edge across the axis, or `n` above the ports
the edge declares raises `InvalidValueError` naming the symbol, the edge, `n` and the count (D102).

```python
from symdef import only_ports, stretch_to_ports

two = only_ports(card, ("1", "2"))
length, offsets = stretch_to_ports(two, "x", Direction.S, 2)
assert offsets == {"1": 4, "2": 5}
narrow = stretch(two, "x", length, offsets)
assert [p.position.x for p in narrow.ports] == [4, 5]
```

A port with `pattern = true` is one port that repeats along its edge. Give a symbol one such port
on its edge (named ports may share the edge, D108), with a cut on that edge's axis (x for N and S, y for E and W); the
rule `port-pattern` checks both, that the edge has one pattern port, and that the port is in no node or path. `n` is given at the call
and runs from 1 to `MAX_REPEAT`. The order is `stretch_to_ports`, then `stretch`, then
`pattern_ports(symbol, edge, n, *, port_format)`: copy `k` of port `p` is `port_format` filled in (`k.p` for `"{k}.{port}"`), a pitch after copy `k-1`, and it
brings its bound lead and its `marking.k.p` slot (D104). An edge with no pattern port behaves as in
D102. An N or S pattern edge shares the x axis with a stretch for the box's texts: pass the longer
of the two lengths to `stretch`, with the offsets of both. `pattern_ports` raises `InvalidValueError`
for `n` outside 1 to `MAX_REPEAT`, an edge with no pattern port, or a body too short for the copies.

```python
from symdef import Port, Slot, Stretch, pattern_ports

bar = replace(
    card,
    elements=(
        Polyline((Point(0, 0), Point(2, 0), Point(2, 2), Point(0, 2)), closed=True),
        Line(Point(1, 2), Point(1, 3), port="p"),
    ),
    ports=(Port("p", Point(1, 3), Direction.S, pattern=True),),
    slots=(Slot("marking.p", Point(1, 3), Direction.S, (1, 1)),),
    nodes=(),
    paths=(),
    stretch=(Stretch("x", 0.5),),
    body=None,
    keepout=None,
)
length, offsets = stretch_to_ports(bar, "x", Direction.S, 4)
four = pattern_ports(
    stretch(bar, "x", length, offsets), Direction.S, 4, port_format=library.port_format
)
assert [p.id for p in four.ports] == ["1.p", "2.p", "3.p", "4.p"]
assert [p.position.x for p in four.ports] == [1, 2, 3, 4]
assert [s.id for s in four.slots] == [f"marking.{k}.p" for k in (1, 2, 3, 4)]
```

Both calls take keyword-only `pitch` (module units, a whole multiple of the wire pitch) or `positions` (n coordinates along the edge, each gap a whole multiple of the wire pitch, all inside the body), never both (D107). On an edge that also holds named ports, `stretch_to_ports` returns offsets for all of them: ports left of the pattern port stay, the pattern port takes the first coordinate, ports right of it move by the run's growth (D108). `pattern_ports` raises if a copy lies less than a wire pitch from a named port.

```python
length, offsets = stretch_to_ports(bar, "x", Direction.S, 3, pitch=2)
wide = pattern_ports(
    stretch(bar, "x", length, offsets), Direction.S, 3, pitch=2, port_format=library.port_format
)
assert [p.position.x for p in wide.ports] == [1, 3, 5]
```

A frame is a symbol with a stretch on both axes and a label slot at a corner;
`stretch(stretch(frame, "x", 120), "y", 80)` makes it 120 by 80 (D53).

`table(row, n, axis, head=None, *, port_format)` makes `n` copies of a row, each stepped by the row's body extent
along the axis (D54). Copy `k` renames its ports by `port_format`, as `repeat` does (`<k>.<port>` for `"{k}.{port}"`), `marking.<port>` to
`marking.<k>.<port>` and any other slot `<id>` to `<k>.<id>`; every caller passes `library.port_format`. A `head` keeps its own ids and, if it
has a stretch on the axis, is first stretched to the rows' total extent on that axis; without one it
keeps its width. The head stays where it is authored, relative to row 1. The cap is 64 rows.

```python
from symdef import body_box, table

row = replace(card, stretch=())
head = replace(
    card,
    ports=(),
    elements=(Polyline((Point(0, -4), Point(32, -4), Point(32, 0), Point(0, 0)), closed=True),),
    slots=(Slot("heading", Point(2, -2), Direction.E, (6, 1)),),
    stretch=(Stretch("x", 16),),
)
cores = table(row, 4, "x", head=head, port_format=library.port_format)
assert {"1.1", "4.4"} <= {p.id for p in cores.ports}
assert {"heading", "marking.2.1", "3.tag"} <= {s.id for s in cores.slots}
assert body_box(cores).width == 128  # the head spans the four rows
```

`row` may be a sequence of `n` unlike rows, each stepped by its own body extent. Keyword-only `gaps` (n-1 numbers, extra space after rows 1 to n-1) or `positions` (the coordinate of each row's low edge, never overlapping) replace the even step, and `head_align` ("start", "center" or "end") sets how the narrower of the head and the rows sits in the wider; a head wider than its rows is then kept as it is (D109).

```python
gapped = table(row, 3, "x", gaps=(1, 2), port_format=library.port_format)
assert (
    body_box(gapped).width
    == body_box(table(row, 3, "x", port_format=library.port_format)).width + 3
)
```

`fitted_table(row, axis, texts, library, text_height, *, port_format, head=None, head_texts=None, fit="cross")` returns the same table, with each column as wide as the widest text set in it (D94). `texts` holds one mapping of slot id to text for each row. The texts are set in `library.font` at `text_height`; the widest in each column, and the head's `head_texts`, are rounded up to whole grid divisions. A column's cut grows by that less the slot's own box, never below zero, so the row's pads stay. The library needs a font, and a text whose slot has no cut across its box raises `InvalidValueError`. With `fit="step"` the rows grow along `axis` instead, so each row's step holds its widest text and the marking boxes of neighbouring rows never overlap; use it for a table whose texts run along the stepping axis, such as pins on an N or S edge. The head's texts, which may have several lines, then fit the head along both axes (D109).

```python
from symdef import (
    Direction,
    FontMetrics,
    Grid,
    Library,
    Line,
    Point,
    Reference,
    Slot,
    Status,
    Stretch,
    Symbol,
    SymbolKind,
    Weight,
    body_box,
    fitted_table,
    table,
)

font = FontMetrics(
    name="My Sans",
    units_per_em=1000,
    cap_height=700,
    ascent=900,
    descent=200,
    advances={Weight.NORMAL: {"A": 650, "B": 650, "i": 250}, Weight.THICK: {}},
    default_advance={Weight.NORMAL: 600, Weight.THICK: 600},
)
sized = Library("S", "S", "", {}, font=font, grid=Grid(divisions_per_module=8), port_format="{k}.{port}")
row = Symbol(
    "row",
    SymbolKind.SYMBOL,
    Status.UNVERIFIED,
    Reference("X", "1"),
    (Line(Point(0, 0), Point(10, 0)), Line(Point(0, 2), Point(10, 2))),
    slots=(
        Slot("a", Point(1, 1), Direction.E, (4, 1)),
        Slot("b", Point(6, 1), Direction.E, (3, 1)),
    ),
    stretch=(Stretch("x", 3), Stretch("x", 7.5)),
)
sized_table = fitted_table(
    row, "y", [{"a": "AB"}, {"a": "ABiAB"}], sized, 2, port_format=library.port_format
)
assert (
    body_box(sized_table).width
    > body_box(table(row, 2, "y", port_format=library.port_format)).width
)
```

`[font] text_block` picks how a text block is set. "cap" (the default) puts rows 1.5 cap heights apart with the block centred on its cap height. "grid" puts rows the text height rounded up to whole divisions apart, snaps the block top down to a division and the baseline an ascent below it; a centred text sits at the box's start edge plus half its divisions, floored (D96); `slot_lines`, `text_box` and `slot_box` take the library's `grid` for it (D95). `to_fragment_mm` steps its slot texts by the same rows (D152).

`fitted_symbol(symbol, texts, library, text_height)` does the same for one symbol (D95). Each slot named
in `texts` must hold its text as `text_box` measures it, a multi-line text by its whole block and a
turned slot's text along y. The extent is rounded up to whole grid divisions and the cut across the
slot's box grows by that less the slot's own extent, through `stretch`. A text that fits changes
nothing and needs no cut; a slot that must grow and has no cut across its box on that axis raises
`InvalidValueError`.

A symbol set declares wire styles in `library.toml` as `[[wire]]` with `id`, `weight` (`normal` or
`thick`) and `style` (`solid` or `dashed`). `wire(library, style_id, points)` returns an
element-kind symbol of one open polyline in that style; an unknown id raises `UnknownNameError`.
`closed=True` joins the last point back to the first, so the closing corner is mitred like the others
and not left as two butt caps; it needs three points (D95). A short stub to a marker is such a wire,
in a style you name `marker`. The
resolved bundle carries the styles, so a library read with `load_bundle` can draw wires (D56).

```python
from symdef import Style, Weight, WireStyle, wire

styled = replace(library, wires=(WireStyle("link", Weight.NORMAL, Style.DASHED),))
link = wire(styled, "link", [(0, 0), (4, 0), (4, 6)])
assert link.elements[0].style is Style.DASHED
```

`lanes=2` draws two parallel polylines in the one symbol, lane 0 on the points and lane k moved
k * `pitch` towards +y on a horizontal run and +x on a vertical one, mitred at the corners.
`pitch` is in modules and defaults to the library's `wire_pitch`. Every run of a multi-lane
wire must be horizontal or vertical, and a closed wire has one lane; a bad value raises
`InvalidValueError` (D99).

```python
trunk = wire(styled, "link", [(0, 0), (10, 0), (10, 10)], lanes=2)
assert [(p.x, p.y) for p in trunk.elements[1].points] == [(0, 1), (11, 1), (11, 10)]
```

A closed polyline may say `fill = "tint"`. The caller passes the colour: `to_svg(symbol,
tint="#cfe8ff")`, `to_fragment(symbol, tint=...)` and `to_fragment_mm(..., tint=...)` take a
`#rgb`, `#rrggbb` or letters-only colour name, and without a tint a tinted polyline is unfilled
(D57).

```python
from symdef import Fill

shape = Polyline((Point(0, 0), Point(4, 0), Point(4, 4)), closed=True, fill=Fill.TINT)
tinted = replace(card, elements=(shape,))
assert 'fill="#cfe8ff"' in to_fragment(tinted, tint="#cfe8ff")
```

## Bound leads and muted symbols

A symbol's leads are the strokes (lines, polylines and arcs, not circles) bound to a port with `port = "..."`. A stroke may bind a port with `port`, so a lead drawn as a polyline hides with its port. `leads(symbol, ports)` keeps
the leads of the ports you name and drops the rest, so an unwired port draws no stub. An id the
symbol does not hold raises `UnknownNameError`; after `table` or `repeat` the ids carry their prefix
(`1.a`). The toolkit knows no net: you decide which ports are wired (D59).

`only_ports(symbol, ports)` goes further: it keeps the listed ports with their leads and their
`marking.<port>` slots and drops every other port with its lead and marking slot, so a symbol with
spare ports keeps no keep-out or off-grid port for them. Call it before `stretch`. An unknown id
raises `UnknownNameError` naming the id and the symbol (D102).

```python
from symdef import leads, only_ports

wired = leads(card, ("1",))
assert [e.port for e in wired.elements if isinstance(e, Line) and e.port] == ["1"]
assert [p.id for p in only_ports(card, ("1",)).ports] == ["1"]
```

A line, polyline or arc may say `style = "dash_dot"`. `to_fragment` draws it with a dash of 1 M,
a gap of 0.25 M, a dot of 0.0625 M and a gap of 0.25 M; `to_fragment_mm` takes the four lengths
in millimetres as `dash_dot_mm` and raises `InvalidValueError` when a dash-dot element is drawn
without it (D60).

`to_fragment(symbol, muted="#888")` and `to_fragment_mm(..., muted="#888")` draw a symbol as not
installed: strokes, texts and fills in that colour, every line style as an even dash and gap of
the normal stroke width. Without `muted` the output is unchanged (D61).

```python
dim = to_fragment(card, muted="#888")
assert "#000" not in dim and 'stroke="#888"' in dim
```

## Weighted cuts, moving slots and ticks between rows

`[grid] stretch_split = "weight"` (the default) shares a growth as described next. `"whole"` splits it in whole divisions instead: the growth must be a whole number of divisions, each cut but the last (by position) takes the floor of its weighted share, and the last takes the rest. Two equal cuts grown by 7 divisions take 3 and 4; three equal cuts grown by 7 take 2, 2 and 3. Pass the library's grid to `stretch(symbol, axis, length, grid=library.grid)` or `table(..., grid=library.grid)` to apply it; `fitted_table` and `fitted_symbol` do so already (D97). A single cut takes the whole growth either way.

An axis may carry several cuts. Each has a `weight`, a number above zero that defaults to 1. The
growth, `length` minus the natural extent, is shared among the cuts in proportion to their
weights, and a point moves by the shares of the cuts it lies beyond (D67). With cuts of weight 1
and 3 grown by 8, the first takes 2 and the second 6: a point beyond both moves by 8, a point
between them by 2, and a line across the second grows by 6. A single cut takes the whole growth
whatever its weight. `offsets` applies afterwards, unchanged. Two cuts at the same `at` are a
`stretch-cut` finding.

A slot box is two corners, and `stretch` moves each like a point (D69). A box across a cut grows by
that cut's share, and a box wholly beyond one moves and keeps its size. So the room a slot has after
stretching is the stretched symbol's `slot_box`.

An element of a row symbol may say `between = true` (a line or polyline). `table(row, n, ...)`
draws it in rows 1 to n-1 and leaves it out of row n, so a row of four with one tick shows three
ticks and a single row shows none. A `between` element of the head is drawn as authored, and on a
symbol drawn on its own it is drawn as authored too (D70).

```toml
[[stretch]]
axis = "x"
at = 4
weight = 1

[[stretch]]
axis = "x"
at = 8
weight = 3

elements = [
  { line = [[0, 0], [12, 0]] },
  { line = [[2, -1], [2, 1]], between = true },
]
```

## Drawing slot text

`to_fragment(symbol, texts={...})` and `to_fragment_mm(..., texts={...})` draw the string you pass
for each slot, by slot id, after the symbol's elements. The slot's `side` sets the alignment
and a slot with `turn = true` reads bottom-up. A slot side is where text sits, and a port side is where a wire leaves. Keeping `C` out of `Direction` means a port can never be `C`. A corner side, `Corner.NE`, `SE`, `SW` or `NW` (data `side = "SE"`), grows the box both ways from the slot point, its opposite corner: an `SE` box grows east and south, and a multi-line text stacks away from the side (D131). When a cut falls across it, `fitted_symbol` grows it with the body beyond the cut, so a flag-shaped symbol with a slot on its edge keeps the text inside however many rows it has (D132). The side `C` centres the string on the slot point, and its box is centred on it too (D68). symdef never measures, shrinks or wraps a string, but a `\n` in the string starts a new row (D95):
`to_fragment_mm` draws at your `font_mm`, and `to_fragment` sizes to the box. An empty string draws
nothing; an id that is no slot raises `UnknownNameError`. `required_slots` (the entries `lint` takes)
makes a missing string an `InvalidValueError`, and the check runs only when `texts` is given (D63 to D65).

```python
from symdef import InvalidValueError

tagged = to_fragment(card, texts={"tag": "-A1", "marking.1": "1"})
assert tagged.count("<text") == 2
try:
    to_fragment(card, texts={"tag": "-A1"}, required_slots=("tag", "marking.<port>"))
except InvalidValueError as error:
    assert "marking.1" in str(error)
```

A string with `\n` draws one `<text>` per line. `slot_lines(slot, text, height, font)` gives one
`TextPlacement` per line, `LINE_PITCH` (1.5) cap heights apart, and `text_box` returns the box of the
whole block; `text_boxes_prefix(slot, lines, height, font)` gives the box of each prefix of a line list, measuring each distinct line once (D139). The block is centred on the slot point for `C`, `E` and `W`; `N` grows up from the point
and `S` down. A turned slot stacks its lines west to east, `turn` set on each, and grows west for `W`
and east for `E`. A one-line string is placed exactly as before.

## Measuring text and the grid

A library declares its font and may declare its grid in `library.toml`. The `[font]` table is
required: a `library.toml` or bundle without one is refused at load, naming the key (D124). Both are
frozen in the loaded `Library` (`Library.font`, `Library.grid`).

```toml
[grid]
module_mm = 2.5            # above zero
divisions_per_module = 8   # a power of two
wire_pitch = 8             # divisions between wire lanes; every port sits on it
wire_pitch_fine = 4        # must divide wire_pitch; no third pitch
outline_margin = 16        # optional, no default: divisions a unit outline stands off its contents

[font]
name = "Planted"           # a label, it changes no measure
family = "Planted"         # optional, default name: the family a renderer resolves the font by
units_per_em = 1000
cap_height = 700
ascent = 800
descent = 200
[font.default_advance]     # for a character not listed below, one per weight
normal = 500
thick = 560
[font.advances.normal]     # one advance table per weight, each its own glyph by glyph
A = 600
i = 300
[font.advances.thick]
A = 660
i = 340
[font.heights]             # optional: names to capital heights in mm
smallest = 1.8
body = 2.5
```

`FontMetrics.family` is the family a renderer resolves the font by. In the `name` and `files` form it is read from the font file (the typographic family, name ID 16, else ID 1), and a `family` key there is an error.

A library that wants the measure the toolkit used without a font declares `units_per_em = 1000`,
`cap_height = 720`, empty advance tables and `default_advance` 600 for each weight. `text_width(font, text, height, weight=Weight.NORMAL)` is the width of a
string; `em_height(font, cap)` is the text height whose capital is `cap` tall, so a drawing stated in capital heights converts once, here; `body_box(symbol, font)`, `keepout_box(symbol, font)` and `slot_box(slot, text, height,
font, grid)` measure with it. `slot_text(slot, text, height, font, grid)` returns a `TextPlacement(point, anchor,
turned)`: where the string sits for the slot's side.

With no `[grid]` the grid is `DEFAULT_GRID` (2.5 mm, 8 divisions). `to_divisions(grid, v)` returns
the whole divisions of an on-grid value and raises `InvalidValueError` naming an off-grid one;
`from_divisions(grid, n)` is the reverse; `ceil_divisions(grid, v)` rounds a measured extent up to
whole divisions, ignoring float noise of 1e-9; `floor_divisions(grid, mm)` rounds a length in millimetres down to whole divisions, with the same tolerance, and refuses a negative or non-finite length. `reference_cell(columns, rows, width, height, point)` returns the (column label, row label) of the reference-grid cell holding a `GridPoint` of a page frame's content box, `width` by `height` divisions: `columns` run left to right, `rows` top to bottom, a shared edge belongs to the max-side cell and the far edge to the last; a point outside raises `ReferenceCellError` naming the point and the grid, never a clamp. `reference_labels(columns, rows, column_kind="letters", row_kind="numbers", row_order="top_down")` returns the labels for those counts as a pair of tuples: `"letters"` (A to Z, at most 26) or `"numbers"`, and `row_order="bottom_up"` counts the row labels from the bottom; anything else raises `InvalidValueError` (D143). `reference_origin(columns, rows, width, height, cell)` is its inverse: the cell's min corner as a `GridPoint`, the first whole division that `reference_cell` places in the cell; an unknown label raises `InvalidValueError` naming the known ones (D144). `lint` takes the grid to check against. `snap(v, grid)`
and `on_grid(v, tol, grid)` take it as a trailing argument; with none they use `DEFAULT_GRID`, so a call
without a grid gives the output it always gave. `Grid(module_mm, divisions_per_module, wire_pitch=8, wire_pitch_fine=4)` raises
`InvalidValueError` for a module not above zero, divisions not a power of two, or a pitch that is not a whole number above zero or a fine pitch that does not divide the standard one, naming the value and the fix. A port off the standard pitch is a load error (`port-off-wiring-grid`). `FontMetrics.heights` holds the `[font.heights]` names; symdef does not interpret them.

## Free text

`text_tag(content, point, height_mm, *, anchor, font_family, turn=False, weight=Weight.NORMAL,
tint=None, muted=None)` returns one `<text>` in millimetres at the baseline `point`, aligned by
`anchor` (`"start"`, `"middle"` or `"end"`); `turn` rotates it -90 degrees about the point and
`Weight.THICK` makes it bold. `corner_text(box, corner, height, font, *, turn=False)` gives the `TextPlacement`
for a text hung inside `box` on `"NW"`, `"NE"`, `"SW"` or `"SE"`: the capitals touch the north
edge, or the baseline sits on the south edge (D100). With `turn=True` the text reads bottom-up: it
starts at the south edge or ends at the north edge, and the capitals touch the west edge or the
baseline sits on the east edge (D134). `text_footprint(font, text, cap_height_mm, grid, *, turn=False)`
returns the (width, height) of a text of one or more lines in whole divisions, the widest line by the block height under the font's `text_block` rule (D136). That height is the em box plus the extra lines' pitch, so it contains the drawn block (cap height plus the extra lines), which is about 0.28 em smaller; with `turn` the two are exchanged,
which is the (thickness, reading length) a `turn = true` slot declares as its `box` (D134).

```python
from symdef import Box, Point, corner_text, text_tag

placed = corner_text(Box(Point(10, 20), Point(30, 24)), "SE", 2.5, None)
tag = text_tag("K1", placed.point, 2.5, anchor=placed.anchor, font_family="Sans")
assert tag.startswith('<text x="30" y="24" font-size="2.5" text-anchor="end"')
```

A `content` with line breaks gives one `<text>` per line, stacked as slot text is: `LINE_PITCH` cap
heights apart, the first line at the point (the block centred on it with `at="centre"`). A font whose `text_block` is
"grid" is stacked by the cap rule here (D145).

```python
two = text_tag("K1\nK2", Point(10, 20), 2.5, anchor="start", font_family="Sans")
assert two.count("<text") == 2
```

`text_tag` also takes `data`, `(name, value)` pairs written as `data-NAME="value"` after the `class` (D146), `classes` (the element's `class`, left out when empty) and `at`, which says
what `point` is across the line: `"baseline"` (the default), `"top"` (the top of the em box, so the
baseline lies `ascent` below it, or to the right of it when `turn` is set) or `"centre"` (the middle
of the em box; with `turn` the text reads upward centred on the point). `top` and `centre` take the
ascent from `font=`, a `FontMetrics`, and raise `InvalidValueError` without one (D117).

With a font, `text_tag(..., font=)` and the slot texts of `to_fragment_mm(..., library=)` carry
`textLength`, the line's `text_width`, and `lengthAdjust="spacingAndGlyphs"`, so a viewer that
lacks the font still draws the measured width. A text drawn without a font carries neither (D149).
`to_fragment_mm(..., font_weight=Weight.THICK)` draws the slot texts bold and measures them with the
bold face (D150).

`text_ink_box(content, point, height_mm, *, anchor, font, turn=False)` returns the `Box` one line of `text_tag` covers: its `text_width` by one cap height, with `anchor` naming the end on `point`; with `turn` the box lies west of `point` and the text reads upward. It is `corner_text` read the other way (D147).

`read_ink(svg)` reads a page symdef wrote and returns an `Ink` in sheet millimetres (`groups` holds, for each `<g>` with a class, an `InkGroup` of its `ident`, `classes`, `data` and own `ink`; ink belongs to the nearest such group): `segments` (lines, polylines, polygons with their closing side), `arcs` (`InkArc`: start, end, radius), `circles` and `texts` (`InkText`: point, anchor, size, string, turn). It reads `svg g title text line polyline polygon rect circle path` (a `title` is ignored, a `rect` is four segments from its top-left corner clockwise), path `M` and `A`, and `translate` and quarter-turn `rotate`; anything else, such as `scale`, `use` or a path `L`, raises `InvalidValueError`. Pair it with `text_ink_box` to find where each text lies (D147).

## Bare shapes in millimetres

`group_mm(body, at, *, classes="", ident="", data=(), title="")` puts a fragment inside one `<g id="..." class="..." data-NAME="..." transform="translate(x y)">` that moves it to `at`, a point in millimetres; each of `ident`, `classes`, `data` and `title` is left out when empty. `title` becomes a `<title>` as the group's first child; `to_fragment_mm` takes `ident`, `classes`, `data` and `title` too, on its own `<g>`. An `ident` with whitespace or a data name outside `[a-z][a-z0-9-]*`, or repeated in one `data`, raises `InvalidValueError`; values and titles are escaped (D146). The body is written as given (D125).

`rect_mm(box, *, library, weight, stroke, fill, dash=None, classes="")`,
`outline_mm(box, *, library, weight, stroke, dash=None, classes="")` and
`line_mm(a, b, *, library, weight, stroke, dash=None, classes="")` each return one SVG element
(`outline_mm`, when dashed, four) in millimetres on an absolute sheet. `box` is `(x, y, width,
height)`. The width is `library.lines[weight]` and has no default; `dash` is a key of `library.dash`
or `None`; `stroke` and `fill` are written as you give them, each `#rgb`, `#rrggbb` or a colour
name, and the shapes read no stylesheet. A dashed outline is four lines drawn left to right and top
down (top, bottom, left, right), so the dashes of facing edges start at the same corner. A
polyline wire is `wire(library, style_id, points)` through `to_fragment_mm`, as above. Every number
is printed with at most four decimals (half-even), by symdef alone (D117, D118).

`sheet_svg(width_mm, height_mm, body, *, margin_mm)` wraps `body`, drawn in millimetres, in the
`<svg>` root of a page `width_mm` by `height_mm`. A margin `m` widens the page by `m` on every side
(the viewBox starts at `-m -m`); a margin of 0 is the plain page. `margin_mm` is required: symdef
holds no margin default (D122). `sheet_svg` writes its numbers as the shapes do, a whole number of mm without `.0` (D141).

```python
import xml.etree.ElementTree as ET

from dataclasses import replace

from symdef import (
    Point,
    Style,
    Weight,
    WireStyle,
    load_library,
    line_mm,
    outline_mm,
    text_tag,
    to_fragment_mm,
    wire,
)

regular = (fonts / "DejaVuSansCondensed.ttf").read_bytes()
bold = (fonts / "DejaVuSansCondensed-Bold.ttf").read_bytes()
shapes = replace(
    load_library(root).with_settings(
        lines={Weight.NORMAL: 0.25, Weight.THICK: 0.5, Weight.RULE: 0.18},
        dash={"dashed": [1.25, 0.625], "dash_dot": [2.5, 0.625, 0.15625, 0.625], "long": [4, 1]},
        font=(regular, bold),
    ),
    wires=(WireStyle("core", Weight.NORMAL, Style.SOLID),),
)
body = outline_mm((0, 0, 40, 20), library=shapes, weight=Weight.NORMAL, stroke="#000", dash="long")
body += line_mm((0, 8), (40, 8), library=shapes, weight=Weight.THICK, stroke="#000")
body += text_tag(
    "K1", Point(2, 1), 3.4, anchor="start", font_family="Sans", at="top", font=shapes.font
)
body += text_tag(
    "UP",
    Point(38, 14),
    3.4,
    anchor="middle",
    font_family="Sans",
    turn=True,
    at="centre",
    font=shapes.font,
    classes="label",
)
body += to_fragment_mm(
    wire(shapes, "core", [(1, 12), (6, 12), (6, 18)]),
    module_mm=1.0,
    font_family="Sans",
    font_mm=3.4,
    cap_ratio=0.72,
    library=shapes,
)
sheet = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-0.125 -0.125 40.25 20.25">{body}</svg>'
assert len(ET.fromstring(sheet).findall(".//{*}line")) == 5
assert 'stroke-dasharray="4 1"' in sheet and 'stroke-width="0.5"' in sheet
```

## A consumer's font, grid and line widths

`[font]` may name the font files instead of listing metrics; `symdef build` measures them into the
bundle. `files` are paths relative to `library.toml`. No TTF holds the text sizes, so `heights`,
the capital heights in millimetres by name, are written beside `files`. `[lines]` gives each weight a width in
millimetres (`normal`, `thick` and `rule`), and a `[[wire]]` weight needs one. `[dash]` names dash patterns in
millimetres. A library that uses the `dashed` style needs `dashed = [dash, gap]`, and one that uses
`dash_dot` needs `dash_dot = [dash, gap, dot, gap]`; any other name is data you read yourself.

```toml
[font]
name = "My Sans"
files = { regular = "fonts/MySans.ttf", bold = "fonts/MySans-Bold.ttf" }
heights = { smallest = 1.8, body = 2.5, heading = 3.5, large = 5.0 }

[lines]
normal = 0.25
thick = 0.5
rule = 0.18

[dash]
dashed = [1.25, 0.625]
dash_dot = [2.5, 0.625, 0.15625, 0.625]
```

`measure_font(regular, bold)` does the same on bytes, and `Library.with_settings` returns a library
with a new module, font, text heights, line widths or dash patterns. It checks each value, then runs the check
`text-outside-body` over every symbol (a fixed text anchored in the body must fit inside it, measured with the font) and raises `InvalidValueError` naming a hit, as `load_library` does for the library's own font. `fonts` below is the
folder that holds the two files.

```python
from symdef import Weight, load_library, measure_font

regular = (fonts / "DejaVuSansCondensed.ttf").read_bytes()
bold = (fonts / "DejaVuSansCondensed-Bold.ttf").read_bytes()
metrics = measure_font(regular, bold)
assert metrics.advances[Weight.NORMAL]["A"] == 1260

library = load_library(root)
custom = library.with_settings(module_mm=2.0, font=(regular, bold))
assert custom.grid.module_mm == 2.0 and custom.font.name == "DejaVu Sans Condensed"
```

## Measuring in whole divisions, and drawing where it was measured

`measure(symbol, orientation, library, texts=None, text_height=None, *, attach=None, stretch=None)` returns a `Measure`: the body
box, keepout box, slot boxes and ports of the symbol turned to `orientation`, as `GridBox` and
`GridPort` values in whole divisions of `library.grid`. Boxes round outward; a port off the grid
raises `InvalidValueError`. `to_placed_fragment(symbol, orientation, at, library, ...)` draws the
turned symbol inside one `translate` read from a `GridPoint`, so the caller converts nothing.
`to_fragment_mm` is listed for removal in 0.13.

`attach={slot_id: symbol}` makes room for a symbol drawn at a slot, such as a contact table beside a
coil: its keep-out box hangs on the turned slot's point and side, as a slot's box does, and joins `slots[slot_id]` and `keepout`.
A key that is not a slot id raises `UnknownNameError`. Build the symbol with `table(row, n, "y")`.

`stretch={axis: length}` measures the symbol as `stretch` would make it, without building it. Each axis is stretched by its length with `grid=library.grid`; the order of the axes does not change the result. The stretched symbol is then turned to `orientation`. So `measure(card, o, library, stretch={"x": 112}) == measure(stretch(card, "x", 112, grid=library.grid), o, library)` (D111). `length` is in module units, as for `stretch`, and raises what `stretch` raises. To draw the stretched symbol, call `stretch`.

```python
from symdef import GridPoint, Orientation, measure, to_placed_fragment

contact = library.get("make-contact")
measured = measure(contact, Orientation.R90, library)
assert measured.body.max.x > measured.body.min.x
fragment = to_placed_fragment(contact, Orientation.R90, GridPoint(16, 8), library)
assert "translate(" in fragment
```

```python
from dataclasses import replace

from symdef import Direction, Line, Point, Slot, table

row = Symbol(
    "row",
    SymbolKind.SYMBOL,
    Status.UNVERIFIED,
    Reference("K", "1"),
    (Line(Point(0, 0), Point(2, 1)),),
)
coil = replace(
    row,
    name="coil",
    elements=(Line(Point(0, 0), Point(4, 0)),),
    slots=(Slot("table", Point(4, 1), Direction.S, (1, 1)),),
)
plain = measure(coil, Orientation.R0, library)
with_table = measure(
    coil,
    Orientation.R0,
    library,
    attach={"table": table(row, 3, "y", port_format=library.port_format)},
)
assert with_table.slots["table"].max.y > plain.slots["table"].max.y
assert with_table.keepout.max.y == with_table.slots["table"].max.y
```

Every error symdef raises derives from `SymdefError` (`InvalidValueError`, `UnknownNameError`,
`UnknownSymbolError`, `LibraryError`). None subclasses `ValueError`, `KeyError` or `OSError`, so catch
`SymdefError`. See [the changelog](CHANGELOG.md) for what moved in each release.

## The text root of a tag slot

`tag_roots(symbol, orientation, library, *, gap, marking_height)` returns four `TextRoot` values, in
whole divisions of `library.grid`, in the frame `measure` uses (y down). The order is top-left,
bottom-left, top-right, bottom-right. A `TextRoot(x, y, h, v)` is a point where a text starts: `h` is
its horizontal alignment there (`"right"` means the text extends to the left of the point) and `v`
its vertical one (`"baseline"`, or `"top"` for a text that hangs below the point).

The top-left root is the text root of the symbol's `tag` slot. When a port leaves the top edge of the
body, the point is `gap` to the left of the leftmost such port and level with the baseline on which
symdef sets a text in that port's `marking.<port>` slot; if that point lies inside the body, it is
lifted to the body's top edge. When no port leaves the top edge, the point is the body's left edge,
`gap` above its top edge. When the `tag` slot lies wholly inside the body, all four roots are that
slot's start edge and baseline. The other three roots reflect the first through the body's centre,
left-right, top-bottom or both, and each reflection swaps `"right"` with `"left"` or `"baseline"` with
`"top"`, so a reflected text hangs away from the body as the original does.

`gap` is in pole units: it is multiplied by `pole_pitch(symbol)` and by `library.grid.divisions_per_module`,
and rounded to the nearest whole division, halves up. `marking_height` is the height `slot_text` takes;
it sets the baseline of a `marking.<port>` slot, and of a `tag` slot inside the body. A symbol with no
`tag` slot raises `UnknownNameError`; a negative `gap`, or a `marking_height` not above zero, raises
`InvalidValueError`.

```python
from symdef import (
    Direction,
    Grid,
    Library,
    Line,
    Orientation,
    Point,
    Port,
    Reference,
    Slot,
    Status,
    Symbol,
    SymbolKind,
    TextRoot,
    tag_roots,
)

corners = [Point(-2, 4), Point(2, 4), Point(2, 12), Point(-2, 12)]
frame = tuple(Line(a, b) for a, b in zip(corners, [*corners[1:], corners[0]]))
marked = Symbol(
    "marked",
    SymbolKind.SYMBOL,
    Status.UNVERIFIED,
    Reference("X", "1"),
    frame,
    ports=(Port("1", Point(0, 4), Direction.N),),
    slots=(
        Slot("tag", Point(3, 8), Direction.E, (1, 1)),
        Slot("marking.1", Point(0, 3), Direction.N, (1, 1)),
    ),
)
whole = Library(
    "S", "S", "", {}, font=font, grid=Grid(divisions_per_module=1, wire_pitch=1, wire_pitch_fine=1),
    port_format="{k}.{port}",
)
roots = tag_roots(marked, Orientation.R0, whole, gap=0.5, marking_height=2)
assert roots[0] == TextRoot(-2, 3, "right", "baseline")
assert roots[3] == TextRoot(2, 13, "left", "top")
```

## Turning and small accessors

`orient_point`, `orient_direction` and `orient_box(box, orientation)` turn a point, a direction and
a box about the symbol's origin as `orient` does: mirror x first, then clockwise quarter turns.
`Box.union(*boxes)` joins boxes, `pole_pitch(symbol)` is the spacing `repeat` uses (the default
included), `pole_port(k, port_id, port_format)` is a port's id in pole `k`, and `nodes_of(symbol)` lists every
node, the declared ones then one per unlisted port.

`load_library` and `load_bundle` return a library whose `symbols` mapping is read-only: assigning
into it raises `TypeError`.

## Consuming

Install with `uv add symdef`, or pin the toolkit to an exact version from PyPI, never a range:

```toml
dependencies = ["symdef==X.Y.Z"]
```

Replace `X.Y.Z` with a released version. A change a consumer needs lands here first, is
released under a new tag, and the consumer then bumps its pin.
`LIBRARY_VERSION` is the installed version as a constant. The package has no runtime dependency
(D49). The spec ships as package data and is read through `importlib.resources` (D38).

## Where to read more

- The spec for exact definitions; DECISIONS.md for every choice the spec left open.
- `README.md` for the short tour, `CLAUDE.md` and `AGENTS.md` for how to work on the toolkit.
