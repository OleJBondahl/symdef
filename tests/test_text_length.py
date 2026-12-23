"""A text drawn with a font carries the width symdef measured (D149)."""

import re
from pathlib import Path
from typing import Any

import symdef
from symdef import Point, Weight, read_ink, text_tag, text_width, to_fragment_mm

LIB = symdef.load_library(Path(__file__).parent.parent / "docs" / "tutorial-set")
SYM = next(s for s in LIB.symbols.values() if s.slots)
MM: dict[str, Any] = {
    "module_mm": 2.5,
    "weights_mm": {Weight.NORMAL: 0.25},
    "font_family": "A",
    "font_mm": 2,
}
TEXTS = {slot.id: "W1\nii" for slot in SYM.slots}
LAST = r'font-size="2"[^>]*textLength="([^"]+)" lengthAdjust="spacingAndGlyphs">([^<]*)<'


def test_textlength_is_the_measured_width_only_with_a_font():
    svg = to_fragment_mm(SYM, library=LIB, texts=TEXTS, **MM)
    bold: dict[str, Any] = {"anchor": "start", "font_family": "A", "weight": Weight.THICK}
    svg += text_tag("W1\nii", Point(1, 2), 2, font=LIB.font, **bold)
    found = re.findall(LAST, svg)
    assert len(found) == svg.count("<text") == 2 * len(TEXTS) + 2
    for n, (length, line) in enumerate(found):
        weight = Weight.THICK if n >= 2 * len(TEXTS) else Weight.NORMAL
        assert float(length) == round(text_width(LIB.font, line, 2, weight), 4)
    plain = to_fragment_mm(SYM, cap_ratio=0.7, texts=TEXTS, **MM)
    assert "textLength" not in plain + text_tag("W1", Point(1, 2), 2, **bold)


def test_a_bold_fragment_is_drawn_and_measured_bold():
    svg = to_fragment_mm(SYM, library=LIB, texts=TEXTS, font_weight=Weight.THICK, **MM)
    found = re.findall(LAST, svg)
    assert len(found) == svg.count('font-weight="bold"') == svg.count("<text") == 2 * len(TEXTS)
    for length, line in found:
        assert float(length) == round(text_width(LIB.font, line, 2, Weight.THICK), 4)


def test_a_measured_line_keeps_the_spaces_svg_would_collapse():
    lines = " a\nb \nc  d\ne f"
    out = text_tag(lines, Point(1, 2), 2, anchor="start", font_family="A", font=LIB.font)
    assert [' xml:space="preserve" textLength' in t for t in out.split("</text>")[:-1]] == [
        1,
        1,
        1,
        0,
    ]
    ink = read_ink(f'<svg xmlns="http://www.w3.org/2000/svg">{out}</svg>')
    assert [t.string for t in ink.texts] == lines.split("\n")
