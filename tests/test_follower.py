"""`follower`: the elements a pole after the first draws, named in a composite by a part id."""

import json
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from roundtrip import round_trips
from test_bundle import bundle_data
from test_resolve import CONFIG, guide_sources

from symdef.edge_pattern import pattern_ports
from symdef.geometry import Direction, Line, Orientation, Point, Polyline, Style
from symdef.leads import leads, only_ports
from symdef.lint import lint
from symdef.load import library_from_bundle, symbol_from_data, validate_bundle
from symdef.model import Anchor, Path, Port, Reference, Slot, Status, Stretch, Symbol, SymbolKind
from symdef.orient import orient, translate
from symdef.repeat import repeat
from symdef.resolve import resolve_library
from symdef.serialize import symbol_to_data, to_json
from symdef.stretch import stretch
from symdef.table import table

N, E, S = Direction.N, Direction.E, Direction.S
FMT = "{k}.{port}"

LEAD_IN = Line(Point(0, -2), Point(0, -1), port="in")
LEAD_OUT = Line(Point(0, 2), Point(0, 1), port="out")
OPERATOR = Line(Point(-2, 0), Point(-1, 0))


def device(**fields) -> Symbol:
    """A contact with two leads (elements 0 and 1) and an operating mark (element 2)."""
    base = Symbol(
        name="t",
        kind=SymbolKind.SYMBOL,
        status=Status.UNVERIFIED,
        reference=Reference("X", "1"),
        elements=(LEAD_IN, LEAD_OUT, OPERATOR),
        ports=(Port("in", Point(0, -2), N), Port("out", Point(0, 2), S)),
        paths=(Path("in", "out", "switch_open", through=True),),
        slots=(
            Slot("tag", Point(-3, 0), Direction.W, (2, 1)),
            Slot("marking.in", Point(1, -2), E, (1, 1)),
        ),
        follower=(0, 1),
    )
    return replace(base, **fields)


class TestRepeat:
    def test_the_operating_mark_is_drawn_once_and_the_contact_three_times(self):
        result = repeat(device(), 3, port_format=FMT)
        assert result.elements == (
            Line(Point(0, -2), Point(0, -1), port="1.in"),
            Line(Point(0, 2), Point(0, 1), port="1.out"),
            OPERATOR,
            Line(Point(4, -2), Point(4, -1), port="2.in"),
            Line(Point(4, 2), Point(4, 1), port="2.out"),
            Line(Point(8, -2), Point(8, -1), port="3.in"),
            Line(Point(8, 2), Point(8, 1), port="3.out"),
        )

    def test_ports_nodes_paths_and_slots_are_those_of_every_pole(self):
        result = repeat(device(), 2, port_format=FMT)
        assert [p.id for p in result.ports] == ["1.in", "1.out", "2.in", "2.out"]
        assert [p.through for p in result.paths] == [True, False]
        assert [s.id for s in result.slots] == ["tag", "marking.1.in", "marking.2.in"]
        assert result.pole_pitch == 8

    def test_the_result_is_an_ordinary_symbol(self):
        assert repeat(device(), 3, port_format=FMT).follower is None

    def test_one_pole_is_the_whole_symbol(self):
        assert (
            repeat(device(), 1, port_format=FMT).elements
            == repeat(device(follower=None), 1, port_format=FMT).elements
        )

    def test_without_a_follower_every_pole_is_the_whole_symbol(self):
        result = repeat(device(follower=None), 2, port_format=FMT)
        assert len(result.elements) == 6

    def test_a_link_anchor_still_dashes_pole_one_to_the_last(self):
        symbol = device(anchors=(Anchor("link", Point(-1, 0), E),))
        dash = repeat(symbol, 3, port_format=FMT).elements[-1]
        assert dash == Line(Point(-1, 0), Point(7, 0), style=Style.DASHED)

    @given(st.integers(1, 64))
    def test_the_element_count_is_the_lead_pole_plus_the_follower_poles(self, n):
        result = repeat(device(), n, port_format=FMT)
        assert len(result.elements) == 3 + 2 * (n - 1)
        assert len(result.ports) == 2 * n


class TestOtherOperationsKeepTheIndicesTrue:
    def test_a_table_is_already_expanded(self):
        assert table(device(), 2, "y", port_format=FMT).follower is None

    def test_leads_renumbers_the_follower_around_a_dropped_lead(self):
        symbol = device(follower=(1, 2))
        assert leads(symbol, ["out"]).follower == (0, 1)

    def test_leads_without_a_follower_stays_without(self):
        assert leads(device(follower=None), ["out"]).follower is None

    def test_only_ports_renumbers_the_follower(self):
        assert only_ports(device(), ["in"]).follower == (0,)

    def test_a_pattern_port_copies_a_followed_lead_into_the_follower(self):
        card = device(
            name="card",
            elements=(
                Polyline((Point(0, 0), Point(6, 0), Point(6, 2), Point(0, 2)), closed=True),
                Line(Point(1, 2), Point(1, 3), port="p"),
                OPERATOR,
            ),
            ports=(Port("top", Point(0, 0), N), Port("p", Point(1, 2), S, "pole", pattern=True)),
            paths=(),
            slots=(Slot("marking.p", Point(1, 3), S, (1, 1)),),
            stretch=(Stretch("x", 1),),
            follower=(1,),
        )
        out = pattern_ports(card, S, 2, port_format=FMT)
        assert [e.port for e in out.elements if isinstance(e, Line) and e.port] == ["1.p", "2.p"]
        assert out.follower == (1, 2)

    def test_a_pattern_port_with_no_follower_stays_without(self):
        card = device(
            elements=(Line(Point(1, 2), Point(1, 3), port="p"),),
            ports=(Port("p", Point(1, 2), S, "pole", pattern=True),),
            paths=(),
            slots=(),
            follower=None,
        )
        assert pattern_ports(card, S, 1, port_format=FMT).follower is None


def sources_with(follower) -> dict:
    sources = guide_sources()
    sources["push-button"]["follower"] = follower
    return sources


class TestResolve:
    def test_a_part_id_becomes_the_indices_of_that_parts_elements(self):
        resolution = resolve_library(CONFIG, sources_with("contact"))
        assert resolution.findings == {}
        assert resolution.symbols["push-button"].follower == (0, 1, 2)

    def test_the_second_part_gives_the_indices_after_the_first(self):
        resolution = resolve_library(CONFIG, sources_with("actuator"))
        assert resolution.symbols["push-button"].follower == (4, 5)

    def test_a_follower_repeats_one_actuator_and_three_contacts(self):
        sources = sources_with("contact")
        sources["push-button"]["pole_pitch"] = 16
        symbol = resolve_library(CONFIG, sources).symbols["push-button"]
        plain = resolve_library(CONFIG, guide_sources()).symbols["push-button"]
        assert plain.follower is None
        three = repeat(symbol, 3, port_format=FMT)
        assert len(three.elements) == len(plain.elements) + 2 * 3
        assert lint(three) == ()

    def test_a_part_with_a_follower_repeats_into_a_composite_as_an_ordinary_part(self):
        sources = sources_with("contact")
        top = guide_sources()["push-button"] | {
            "name": "Top",
            "reference": {"standard": "Example set", "number": "top"},
            "parts": [{"as": "p", "use": "push-button", "repeat": 2}],
            "ports": {"in": "p.1.in", "out": "p.1.out", "in2": "p.2.in", "out2": "p.2.out"},
            "slots": {"tag": {"at": [-3.5, 0], "side": "W", "box": [6, 1]}},
        }
        sources["top"] = top
        resolution = resolve_library(CONFIG, sources)
        assert resolution.findings == {}
        assert resolution.symbols["top"].follower is None
        assert len(resolution.symbols["top"].elements) == 9

    @pytest.mark.parametrize("value", ["nowhere", "contact.in"])
    def test_a_follower_that_is_no_part_is_a_schema_finding(self, value):
        resolution = resolve_library(CONFIG, sources_with(value))
        assert [(f.rule, f.location) for f in resolution.findings["push-button"]] == [
            ("schema", "/follower")
        ]
        assert "push-button" not in resolution.symbols

    def test_a_part_id_in_a_file_without_parts_is_a_schema_finding(self):
        sources = guide_sources()
        sources["make-contact"]["follower"] = "contact"
        resolution = resolve_library(CONFIG, sources)
        assert [(f.rule, f.location) for f in resolution.findings["make-contact"]] == [
            ("schema", "/follower")
        ]

    def test_a_list_in_a_file_with_parts_is_a_schema_finding(self):
        resolution = resolve_library(CONFIG, sources_with([0]))
        assert [(f.rule, f.location) for f in resolution.findings["push-button"]] == [
            ("schema", "/follower")
        ]

    def test_a_number_is_a_schema_finding(self):
        resolution = resolve_library(CONFIG, sources_with(3))
        assert [f.location for f in resolution.findings["push-button"]] == ["/follower"]


class TestLoadAndSerialize:
    def test_the_resolved_form_writes_the_indices_only_when_set(self):
        assert symbol_to_data(device())["follower"] == [0, 1]
        assert "follower" not in symbol_to_data(device(follower=None))

    def test_the_indices_read_back(self):
        data = symbol_to_data(device())
        assert symbol_from_data(data).follower == (0, 1)
        assert symbol_from_data({**data, "follower": []}).follower == ()
        data.pop("follower")
        assert symbol_from_data(data).follower is None

    def test_the_json_round_trips(self):
        assert round_trips(device())
        assert round_trips(device(follower=None))
        assert json.loads(to_json(symbol_to_data(device())))["follower"] == [0, 1]


def bundle_with(follower):
    data = bundle_data()
    data["symbols"]["make-contact"]["follower"] = follower
    return data


class TestBundle:
    def test_indices_into_the_elements_are_read(self):
        assert validate_bundle(bundle_with([0, 1])) == ()
        library = library_from_bundle(bundle_with([0, 1]))
        assert library.get("make-contact").follower == (0, 1)

    @pytest.mark.parametrize("value", ["contact", [99]])
    def test_a_part_id_or_an_index_past_the_elements_is_reported(self, value):
        (finding,) = validate_bundle(bundle_with(value))
        assert finding.location == "/symbols/make-contact/follower"

    def test_a_negative_index_is_reported_once(self):
        (finding,) = validate_bundle(bundle_with([-1]))
        assert finding.location == "/symbols/make-contact/follower/0"


class TestOrderKeepers:
    def test_orient_translate_and_stretch_carry_the_indices(self):
        symbol = device(stretch=(Stretch("y", 0),))
        assert orient(symbol, Orientation.R90).follower == (0, 1)
        assert translate(symbol, 4, 0).follower == (0, 1)
        assert stretch(symbol, "y", 6).follower == (0, 1)
