"""A slot text is drawn with the line step its box counts, under either `text_block` rule."""

import itertools
import re

import pytest
from test_text_block import CAP, CAP_FONT, FONT_MM, GRID, GRID_FONT, HEIGHT, MODULE_MM, UPM

from symdef import Centre, Corner, Direction, Point, Slot, to_fragment_mm
from symdef.model import Library, Reference, Status, Symbol, SymbolKind
from symdef.slottext import text_box

SIDES = (Centre.C, Direction.N, Direction.S, Direction.E, Direction.W, Corner.SW)


@pytest.mark.parametrize("font", [CAP_FONT, GRID_FONT], ids=["cap", "grid"])
@pytest.mark.parametrize(("side", "turn"), list(itertools.product(SIDES, [False, True])))
def test_every_drawn_line_lies_inside_the_text_box_across_the_stack(side, turn, font):
    slot = Slot("c", Point(4, 1), side, (4, 2), turn)
    reference = Reference("S", "1")
    symbol = Symbol("s", SymbolKind.SYMBOL, Status.UNVERIFIED, reference, (), slots=(slot,))
    library = Library("S", "S", "", {}, font=font, grid=GRID, port_format="{k}.{port}")
    cap = CAP / UPM * HEIGHT * MODULE_MM
    for count in range(1, 33):
        text = "\n".join(["AB"] * count)
        svg = to_fragment_mm(
            symbol,
            module_mm=MODULE_MM,
            font_family="f",
            font_mm=FONT_MM,
            library=library,
            weights_mm={},
            texts={"c": text},
        )
        box = text_box(slot, text, HEIGHT, font, GRID)
        low, high = (box.min.x, box.max.x) if turn else (box.min.y, box.max.y)
        # the baselines along the stack: x for a turned text, y for an upright one
        axis = "x" if turn else "y"
        lines = [float(v) for v in re.findall(rf'<text [^>]*?\b{axis}="([^"]+)"', svg)]
        assert len(lines) == count
        assert low * MODULE_MM - 1e-3 <= min(lines) - cap, count
        assert max(lines) <= high * MODULE_MM + 1e-3, count
