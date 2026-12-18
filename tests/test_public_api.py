"""The public names of guide section 11 import from the package, and its consumer snippet runs."""

import dataclasses
import inspect
from pathlib import Path

import pytest

import symdef
import symdef.authoring
from symdef import (
    Box,
    Element,
    Orientation,
    Symbol,
    body_box,
    keepout_box,
    load_library,
    orient,
    repeat,
    slot_box,
    to_svg,
)
from symdef.authoring import lint

GUIDE_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "guide"

# Guide section 11's API block, plus `Element` (the block writes it as the union of the shapes).
SECTION_11_NAMES = [
    *("Point", "Box", "Direction", "Orientation", "Line", "Polyline", "Circle", "Arc"),
    *("Text", "Port", "Node", "Path", "Anchor", "Slot", "Reference", "Symbol", "Library"),
    *("Finding", "load_library", "load_bundle", "orient", "translate", "repeat", "body_box"),
    *("keepout_box", "slot_box", "to_svg", "Element"),
]


@pytest.mark.parametrize("name", SECTION_11_NAMES)
def test_a_section_11_name_is_public(name):
    assert name in symdef.__all__
    assert getattr(symdef, name) is not None


@pytest.mark.parametrize("name", ["lint", "write_build", "stale_build"])
def test_a_section_11_author_name_is_on_the_author_door(name):
    assert name in symdef.authoring.__all__
    assert name not in symdef.__all__


def test_the_placement_type_is_the_consumers_own():
    assert "Placement" not in symdef.__all__
    assert not hasattr(symdef, "Placement")


def test_the_guide_drawing_library_snippet_runs_on_the_guide_fixtures():
    # The guide's `from exampleset import LIBRARY`, with the guide fixtures as the library and
    # make-contact (a make contact, one through path) in place of circuit-breaker. The `Placement`
    # is left out.
    library = load_library(GUIDE_FIXTURES)
    breaker = orient(
        repeat(library.get("make-contact"), 3, port_format="{k}.{port}"), Orientation.R0
    )

    assert isinstance(breaker, Symbol)
    assert lint(breaker) == ()
    markings = {"1.in": "1", "1.out": "2", "2.in": "3", "2.out": "4", "3.in": "5", "3.out": "6"}
    assert set(markings) == {port.id for port in breaker.ports}

    keepout = keepout_box(breaker)
    assert isinstance(keepout, Box)
    assert keepout.min.x <= body_box(breaker).min.x
    assert keepout.max.x >= body_box(breaker).max.x
    assert all(isinstance(slot_box(slot), Box) for slot in breaker.slots)
    assert all(isinstance(element, Element) for element in breaker.elements)
    assert to_svg(breaker).startswith("<svg")


def shape(function):
    """Return the parameters of a function as (name, kind, default), the way a caller sees them."""
    return [
        (p.name, p.kind.name, "-" if p.default is p.empty else repr(p.default))
        for p in inspect.signature(function).parameters.values()
    ]


def positional(*names):
    return [(name, "POSITIONAL_OR_KEYWORD", "-") for name in names]


# Guide section 11's API block: the sibling repo `exampleset` codes against these exactly.
SECTION_11_SIGNATURES = {
    "load_library": positional("root"),
    "load_bundle": positional("json_path"),
    "orient": positional("symbol", "orientation"),
    "translate": positional("symbol", "dx", "dy"),
    "orient_point": positional("point", "orientation"),
    "orient_direction": positional("direction", "orientation"),
    "orient_box": positional("box", "orientation"),
    "slots_box": positional("symbol"),
    "pole_pitch": positional("symbol"),
    "pole_port": positional("k", "port_id", "port_format"),
    "nodes_of": positional("symbol"),
    "body_box": [*positional("symbol"), ("font", "POSITIONAL_OR_KEYWORD", "None")],
    "keepout_box": [*positional("symbol"), ("font", "POSITIONAL_OR_KEYWORD", "None")],
    "leads": positional("symbol", "ports"),
    "repeat": [*positional("symbol", "n"), ("port_format", "KEYWORD_ONLY", "-")],
    "only_ports": positional("symbol", "ports"),
    "stretch_to_ports": [
        *positional("symbol", "axis", "edge", "n"),
        (
            "grid",
            "KEYWORD_ONLY",
            (
                "Grid(module_mm=2.5, divisions_per_module=8, wire_pitch=8, wire_pitch_fine=4, "
                "stretch_split='weight', declared_outline_margin=None)"
            ),
        ),
        ("pitch", "KEYWORD_ONLY", "None"),
        ("positions", "KEYWORD_ONLY", "None"),
    ],
    "slot_box": [
        *positional("slot"),
        *(("text", "POSITIONAL_OR_KEYWORD", "None"), ("height", "POSITIONAL_OR_KEYWORD", "None")),
        ("font", "POSITIONAL_OR_KEYWORD", "None"),
        (
            "grid",
            "POSITIONAL_OR_KEYWORD",
            (
                "Grid(module_mm=2.5, divisions_per_module=8, wire_pitch=8, wire_pitch_fine=4, "
                "stretch_split='weight', declared_outline_margin=None)"
            ),
        ),
    ],
    "lint": [
        *positional("symbol"),
        ("required_slots", "POSITIONAL_OR_KEYWORD", "()"),
        (
            "grid",
            "POSITIONAL_OR_KEYWORD",
            (
                "Grid(module_mm=2.5, divisions_per_module=8, wire_pitch=8, wire_pitch_fine=4, "
                "stretch_split='weight', declared_outline_margin=None)"
            ),
        ),
    ],
    "to_svg": [
        *positional("symbol"),
        ("module_mm", "KEYWORD_ONLY", "2.5"),
        ("annotate", "KEYWORD_ONLY", "False"),
        ("texts", "KEYWORD_ONLY", "None"),
        ("tint", "KEYWORD_ONLY", "None"),
    ],
    "write_build": positional("library", "root"),
    "stale_build": positional("library", "root"),
    "wire": [
        *positional("library", "style_id", "points"),
        ("closed", "KEYWORD_ONLY", "False"),
        ("lanes", "KEYWORD_ONLY", "1"),
        ("pitch", "KEYWORD_ONLY", "None"),
    ],
    "table": [
        *positional("row", "n", "axis"),
        ("head", "POSITIONAL_OR_KEYWORD", "None"),
        ("port_format", "KEYWORD_ONLY", "-"),
        ("grid", "KEYWORD_ONLY", "None"),
        ("gaps", "KEYWORD_ONLY", "None"),
        ("positions", "KEYWORD_ONLY", "None"),
        ("head_align", "KEYWORD_ONLY", "None"),
    ],
}


@pytest.mark.parametrize("name", SECTION_11_SIGNATURES)
def test_a_section_11_function_has_the_guides_signature(name):
    door = symdef.authoring if name in symdef.authoring.__all__ else symdef
    assert shape(getattr(door, name)) == SECTION_11_SIGNATURES[name]


# The field order of each section 11 dataclass. `Symbol` ends with `lint_allow`, which the guide's
# block does not list (D1); `Library` also has `get`, `__iter__` and `__len__`.
SECTION_11_FIELDS = {
    "Point": ["x", "y"],
    "Box": ["min", "max"],
    "Line": ["start", "end", "weight", "style", "port", "between"],
    "Polyline": ["points", "closed", "fill", "weight", "style", "between", "port"],
    "Circle": ["center", "radius", "fill", "weight"],
    "Arc": ["center", "radius", "start_deg", "end_deg", "weight", "style", "port"],
    "Text": ["content", "position", "height", "weight"],
    "Port": ["id", "position", "direction", "description", "pattern"],
    "Node": ["ports", "potential"],
    "Path": ["from_port", "to_port", "kind", "through"],
    "Anchor": ["id", "position", "direction"],
    "Slot": ["id", "position", "side", "box", "turn"],
    "Reference": ["standard", "number", "edition", "form"],
    "Symbol": [
        *("name", "kind", "status", "reference", "elements", "ports", "nodes", "paths"),
        *("anchors", "slots", "pole_pitch", "lint_allow", "stretch", "body", "keepout", "follower"),
    ],
    "Library": [
        *("standard", "title", "number_pattern", "symbols", "vocabulary", "required_slots"),
        *("wires", "grid", "lines", "dash", "font", "port_format"),
    ],
    "Finding": ["rule", "severity", "message", "location", "orientation"],
}


@pytest.mark.parametrize("name", SECTION_11_FIELDS)
def test_a_section_11_dataclass_has_the_guides_fields_in_order(name):
    cls = getattr(symdef, name)
    assert [field.name for field in dataclasses.fields(cls)] == SECTION_11_FIELDS[name]


def test_the_library_methods_are_the_guides():
    assert shape(symdef.Library.get) == positional("self", "number")
    assert callable(symdef.Library.__iter__)
    assert callable(symdef.Library.__len__)


def test_the_signature_check_can_fail():
    def to_svg_positional(symbol, module_mm=2.5, annotate=False, texts=None): ...  # noqa: FBT002

    def to_svg_renamed(symbol, *, module=2.5, annotate=False, texts=None): ...

    def to_svg_no_default(symbol, *, module_mm, annotate=False, texts=None): ...

    for wrong in (to_svg_positional, to_svg_renamed, to_svg_no_default):
        assert shape(wrong) != SECTION_11_SIGNATURES["to_svg"]


def test_tag_roots_has_the_signature_the_guide_gives():
    assert shape(symdef.tag_roots) == [
        *positional("symbol", "orientation", "library"),
        ("gap", "KEYWORD_ONLY", "-"),
        ("marking_height", "KEYWORD_ONLY", "-"),
    ]
    assert [f.name for f in dataclasses.fields(symdef.TextRoot)] == ["x", "y", "h", "v"]
