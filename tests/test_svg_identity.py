"""Element id, class, data and title on `group_mm`, `to_fragment_mm` and `text_tag` (D146)."""

import hashlib
import xml.etree.ElementTree as ET

import pytest
from svg_golden_symbols import GOLDEN_SYMBOLS

from symdef import Point, Weight, group_mm, text_tag, to_fragment_mm
from symdef.errors import InvalidValueError

W = {Weight.NORMAL: 0.25, Weight.THICK: 0.5}
# sha256 of every output below at the defaults, taken from symdef 0.40.0 before D146.
DEFAULT_DIGEST = "ccdf6fa139680d3d2c2a0085460fa0dd54578260c07bc3203ace7ae386ef693e"
SYMBOL = GOLDEN_SYMBOLS["box"]


def frag(symbol=SYMBOL, *, muted=None, ident="", data=(), title=""):
    return to_fragment_mm(
        symbol, module_mm=2.5, weights_mm=W, dash_mm=(1.2, 0.6), font_family="Arial",
        font_mm=2.0, cap_ratio=0.7, muted=muted, ident=ident, data=data, title=title,
    )  # fmt: skip


def test_defaults_are_byte_identical_to_0_40_0():
    out = []
    for name in sorted(GOLDEN_SYMBOLS):
        s = GOLDEN_SYMBOLS[name]
        out.append(frag(s))
        out.append(frag(s, muted="#888"))
        out.append(group_mm(out[-1], (3.5, 4.25), classes="device"))
        out.append(group_mm(out[-2], (0, -1)))
    out.append(text_tag("K1\nK2", Point(1, 2), 2.5, anchor="start", font_family="A", classes="tag"))
    out.append(text_tag("a<b&c", Point(1, 2), 2.5, anchor="end", font_family="A", turn=True))
    assert hashlib.sha256("\x00".join(out).encode()).hexdigest() == DEFAULT_DIGEST


def test_group_attribute_order_and_title_first():
    out = group_mm(
        "<x/>", (1, 2), classes="c", ident="a:1", data=[("k", "v"), ("n-2", "w")], title="T"
    )
    assert out == (
        '<g id="a:1" class="c" data-k="v" data-n-2="w" transform="translate(1 2)">'
        "<title>T</title><x/></g>"
    )


def test_fragment_identity_comes_first_and_title_is_first_child():
    out = frag(ident="w1", data=[("k", "v")], title="T")
    assert out.startswith('<g id="w1" data-k="v" fill="none" stroke="#000"')
    root = ET.fromstring(out)  # noqa: S314 - this library's own output
    assert root.attrib["id"] == "w1"
    assert root[0].tag == "title"
    assert root[0].text == "T"


def test_muted_fragment_keeps_identity():
    assert frag(muted="#888", ident="w").startswith('<g id="w" fill="none" stroke="#888"')


def test_text_tag_data_follows_class_on_every_line():
    out = text_tag(
        "a\nb", Point(0, 0), 2, anchor="start", font_family="A", classes="c", data=[("o", "x")]
    )
    root = ET.fromstring(f"<r>{out}</r>")  # noqa: S314 - this library's own output
    assert [list(t.attrib)[:2] for t in root] == [["class", "data-o"]] * 2


def test_values_and_titles_are_escaped():
    out = group_mm("", (0, 0), data=[("k", 'a"<&>\n')], title="<b&>")
    root = ET.fromstring(out)  # noqa: S314 - this library's own output
    assert root.attrib["data-k"] == 'a"<&>\n'
    assert root[0].text == "<b&>"
    assert "<b&>" not in out


@pytest.mark.parametrize("ident", ["a b", "a\tb", "a\nb", " a", "a\u00a0b"])
def test_ident_with_whitespace_raises(ident):
    with pytest.raises(InvalidValueError, match="whitespace"):
        group_mm("", (0, 0), ident=ident)
    with pytest.raises(InvalidValueError, match="whitespace"):
        frag(ident=ident)


@pytest.mark.parametrize("name", ["", "A", "1a", "a_b", "a b", "-a", "data-x:y"])
def test_bad_data_name_raises(name):
    with pytest.raises(InvalidValueError, match="data name"):
        group_mm("", (0, 0), data=[(name, "v")])
    with pytest.raises(InvalidValueError, match="data name"):
        frag(data=[(name, "v")])
    with pytest.raises(InvalidValueError, match="data name"):
        text_tag("a", Point(0, 0), 2, anchor="start", font_family="A", data=[(name, "v")])
