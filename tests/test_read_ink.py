"""`read_ink` reads the ink of symdef's written subset; `text_ink_box` is a text tag's box."""

import pytest
from svg_golden_symbols import GOLDEN_SYMBOLS

from symdef import (
    Box,
    FontMetrics,
    Ink,
    InkGroup,
    Point,
    Weight,
    corner_text,
    group_mm,
    read_ink,
    sheet_svg,
    text_ink_box,
    text_tag,
    text_width,
    to_fragment_mm,
)
from symdef.errors import InvalidValueError
from symdef.font import cap_height

FONT = FontMetrics(
    name="t",
    family="T",
    units_per_em=1000,
    cap_height=700,
    ascent=900,
    descent=200,
    advances={Weight.NORMAL: {"A": 600}, Weight.THICK: {"A": 700}},
    default_advance={Weight.NORMAL: 500, Weight.THICK: 600},
)


def page(body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9">{body}</svg>'


def test_line_polyline_and_polygon_give_segments_in_order():
    ink = read_ink(
        page(
            '<line x1="1" y1="2" x2="3" y2="2"/>'
            '<polyline points="0,0 1,0 1,1"/>'
            '<polygon points="0,0 2,0 2,2"/>'
        )
    )
    assert ink.segments == (
        (Point(1, 2), Point(3, 2)),
        (Point(0, 0), Point(1, 0)),
        (Point(1, 0), Point(1, 1)),
        (Point(0, 0), Point(2, 0)),
        (Point(2, 0), Point(2, 2)),
        (Point(2, 2), Point(0, 0)),
    )


def test_a_circle_gives_centre_and_radius():
    ink = read_ink(page('<circle cx="4" cy="5" r="0.5"/>'))
    assert [(c.centre, c.radius) for c in ink.circles] == [(Point(4, 5), 0.5)]


def test_a_path_gives_one_arc_per_a_command_with_its_ends():
    ink = read_ink(page('<path d="M 1 2 A 3 3 0 0 1 4 5 A 3 3 0 1 1 1 2"/>'))
    assert [(a.start, a.end, a.radius) for a in ink.arcs] == [
        (Point(1, 2), Point(4, 5), 3),
        (Point(4, 5), Point(1, 2), 3),
    ]


def test_a_text_gives_its_point_anchor_size_string_and_turn():
    ink = read_ink(
        page(
            '<text x="1" y="2" font-size="2.5" text-anchor="end">a&lt;b</text>'
            '<text x="3" y="4" font-size="2" text-anchor="start" '
            'transform="rotate(-90 3 4)">K</text>'
        )
    )
    assert [(t.point, t.anchor, t.size, t.string, t.turn) for t in ink.texts] == [
        (Point(1, 2), "end", 2.5, "a<b", False),
        (Point(3, 4), "start", 2, "K", True),
    ]


def test_a_text_without_an_anchor_is_start():
    assert read_ink(page('<text x="1" y="2" font-size="2">K</text>')).texts[0].anchor == "start"


def test_nested_translates_add_and_a_group_rotate_turns_ink_and_text():
    ink = read_ink(
        page(
            '<g transform="translate(10 20)"><g transform="translate(1 2)">'
            '<line x1="0" y1="0" x2="1" y2="0"/></g>'
            '<g transform="rotate(-90 1 1)"><line x1="1" y1="1" x2="3" y2="1"/>'
            '<text x="2" y="1" font-size="2">K</text></g></g>'
        )
    )
    assert ink.segments[0] == (Point(11, 22), Point(12, 22))
    assert ink.segments[1] == (Point(11, 21), Point(11, 19))
    assert (ink.texts[0].point, ink.texts[0].turn) == (Point(11, 20), True)


def test_a_double_turn_of_a_text_is_refused():
    with pytest.raises(InvalidValueError, match="turn"):
        read_ink(
            page('<g transform="rotate(180 0 0)"><text x="1" y="1" font-size="2">K</text></g>')
        )


@pytest.mark.parametrize(
    ("body", "word"),
    [
        ('<g transform="scale(2)"><line x1="0" y1="0" x2="1" y2="1"/></g>', "scale"),
        ('<use href="#a"/>', "use"),
        ('<path d="M 0 0 L 1 1"/>', "L"),
        ("<defs/>", "defs"),
        ('<g transform="rotate(45 0 0)"/>', "rotate"),
        ('<g transform="translate(1)"/>', "translate"),
        ('<path d="M 0 0 A 2 3 0 0 1 1 1"/>', "arc"),
    ],
)
def test_anything_outside_the_subset_raises_naming_it(body, word):
    with pytest.raises(InvalidValueError, match=word):
        read_ink(page(body))


def test_a_page_that_is_not_xml_or_not_an_svg_raises():
    with pytest.raises(InvalidValueError, match="XML"):
        read_ink("<svg")
    with pytest.raises(InvalidValueError, match="svg"):
        read_ink("<g/>")


def test_it_reads_what_the_writers_write():
    frag = to_fragment_mm(
        GOLDEN_SYMBOLS["box"], module_mm=2.5, weights_mm={Weight.NORMAL: 0.25, Weight.THICK: 0.5},
        dash_mm=(1.2, 0.6), font_family="Arial", font_mm=2.0, cap_ratio=0.7,
    )  # fmt: skip
    tag = text_tag("K<1>", Point(1.5, 2.25), 2.5, anchor="middle", font_family="A", turn=True)
    ink = read_ink(sheet_svg(40, 40, group_mm(frag + tag, (3.5, 4.25)), margin_mm=0.1))
    assert ink.segments
    assert [(t.string, t.turn, t.anchor, t.size) for t in ink.texts][-1] == (
        "K<1>", True, "middle", 2.5,
    )  # fmt: skip
    assert ink.texts[-1].point == Point(5, 6.5)


def test_four_decimals_survive_the_round_trip():
    ink = read_ink(page('<line x1="1.2346" y1="0.0001" x2="3" y2="2"/>'))
    assert ink.segments[0][0] == Point(1.2346, 0.0001)


def box_of(anchor, *, turn=False, font=FONT):
    box = text_ink_box("AB", Point(10, 20), 2, anchor=anchor, font=font, turn=turn)
    return tuple(pytest.approx(v) for v in (box.min.x, box.min.y, box.max.x, box.max.y))


def rect(x0, y0, x1, y1):
    return (pytest.approx(x0), pytest.approx(y0), pytest.approx(x1), pytest.approx(y1))


def test_an_upright_box_runs_from_the_anchor_by_the_width_and_up_by_the_cap():
    width, cap = text_width(FONT, "AB", 2), cap_height(FONT, 2)
    assert box_of("start") == rect(10, 20 - cap, 10 + width, 20)
    assert box_of("end") == rect(10 - width, 20 - cap, 10, 20)
    assert box_of("middle") == rect(10 - width / 2, 20 - cap, 10 + width / 2, 20)


def test_a_turned_box_reads_upward_with_its_cap_to_the_west():
    width, cap = text_width(FONT, "AB", 2), cap_height(FONT, 2)
    assert box_of("start", turn=True) == rect(10 - cap, 20 - width, 10, 20)
    assert box_of("end", turn=True) == rect(10 - cap, 20, 10, 20 + width)
    assert box_of("middle", turn=True)[1] == pytest.approx(20 - width / 2)


def test_no_font_measures_as_the_default_font_less_text():
    box = text_ink_box("AB", Point(0, 0), 2, anchor="start", font=None)
    assert (box.width, box.height) == (text_width(None, "AB", 2), cap_height(None, 2))


@pytest.mark.parametrize("corner", ["NW", "NE", "SW", "SE"])
@pytest.mark.parametrize("turn", [False, True])
def test_the_box_of_a_cornered_text_sits_on_that_corner_of_its_box(corner, turn):
    outer = Box(Point(5, 6), Point(30, 16))
    placed = corner_text(outer, corner, 2, FONT, turn=turn)
    got = text_ink_box("AB", placed.point, 2, anchor=placed.anchor, font=FONT, turn=placed.turned)
    assert outer.min.x <= got.min.x + 1e-9
    assert got.max.x <= outer.max.x + 1e-9
    assert outer.min.y <= got.min.y + 1e-9
    assert got.max.y <= outer.max.y + 1e-9
    west, north = corner[1] == "W", corner[0] == "N"
    assert (got.min.x if west else got.max.x) == pytest.approx(outer.min.x if west else outer.max.x)
    assert (got.min.y if north else got.max.y) == pytest.approx(
        outer.min.y if north else outer.max.y
    )


def test_an_anchor_outside_start_middle_end_raises():
    with pytest.raises(InvalidValueError, match="text-anchor"):
        read_ink(page('<text x="1" y="2" font-size="2" text-anchor="top">K</text>'))


def test_a_rect_gives_four_segments_from_top_left_clockwise():
    ink = read_ink(
        page('<g transform="translate(1 1)"><rect x="2" y="3" width="4" height="5"/></g>')
    )
    tl, tr, br, bl = Point(3, 4), Point(7, 4), Point(7, 9), Point(3, 9)
    assert ink.segments == ((tl, tr), (tr, br), (br, bl), (bl, tl))


def test_a_title_is_skipped_and_reads_no_ink():
    ink = read_ink(page('<g><title>K1</title><line x1="0" y1="0" x2="1" y2="0"/></g>'))
    assert ink.segments == ((Point(0, 0), Point(1, 0)),)
    assert (ink.texts, ink.arcs, ink.circles) == ((), (), ())


def test_a_group_with_a_title_reads_back():
    body = '<rect x="0" y="0" width="2" height="1"/>'
    assert len(read_ink(page(group_mm(body, (1, 1), title="T"))).segments) == 4


def test_ink_belongs_to_the_nearest_group_with_a_class():
    ink = read_ink(
        page(
            '<line x1="0" y1="0" x2="1" y2="0"/>'
            '<g transform="translate(10 0)" id="K1" class="device a" data-tag="K1" data-n="2">'
            '<g transform="translate(0 5)"><line x1="0" y1="0" x2="1" y2="0"/></g>'
            '<g class="terminal"><circle cx="0" cy="0" r="1"/></g>'
            "</g>"
            '<g class="wire"/>'
        )
    )
    device, terminal, wire = ink.groups
    assert (device.ident, device.classes, device.data) == (
        "K1",
        "device a",
        (("tag", "K1"), ("n", "2")),
    )
    assert device.ink == Ink(((Point(10, 5), Point(11, 5)),), (), (), ())
    assert terminal == InkGroup("", "terminal", (), Ink((), (), (ink.circles[0],), ()))
    assert wire == InkGroup("", "wire", (), Ink((), (), (), ()))
    assert ink.segments == ((Point(0, 0), Point(1, 0)), (Point(10, 5), Point(11, 5)))


def test_a_group_reads_what_group_mm_writes():
    body = '<line x1="0" y1="0" x2="1" y2="0"/>'
    fragment = group_mm(body, (1, 1), ident="S1", classes="device", data=(("tag", "<K&1>"),))
    (group,) = read_ink(page(fragment)).groups
    assert (group.ident, group.classes, group.data) == ("S1", "device", (("tag", "<K&1>"),))
    assert group.ink.segments == ((Point(1, 1), Point(2, 1)),)
