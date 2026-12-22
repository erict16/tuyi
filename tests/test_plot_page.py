"""PDF pages show the drawing itself, and proxy labels print as characters.

Real cases (Nov 2026): the SHM-KX circuit diagram printed as a dot because a
few empty blocks sit 90 m away; the SHZVIII outline printed small for one
stray hatch; its proxy leader labels printed as \\U+5E26\\U+7535....
"""
import unittest
from unittest import mock

import ezdxf
from ezdxf.entities import Text

from backend.drawings import _plot_frontend, _prepare_plot_text
from backend.sheet_pdf import plot_extents


def _sheet(msp, x0=0.0, y0=0.0, size=100.0, count=60):
    msp.add_lwpolyline([(x0, y0), (x0 + size, y0), (x0 + size, y0 + size), (x0, y0 + size)], close=True)
    for i in range(count):
        msp.add_line((x0 + 5, y0 + i), (x0 + 90, y0 + i))


class PlotExtentsTests(unittest.TestCase):
    def test_a_few_far_objects_do_not_shrink_the_drawing(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _sheet(msp)
        msp.add_circle((90000, -3000), 1)
        msp.add_text("x", dxfattribs={"insert": (50000, 4000), "height": 2})
        self.assertEqual(plot_extents(msp), (0.0, 0.0, 100.0, 100.0))

    def test_blank_text_far_away_does_not_widen_the_page(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _sheet(msp, count=20)
        for i in range(20):
            msp.add_text(" ", dxfattribs={"insert": (50000 + i, 4000), "height": 2})
        self.assertEqual(plot_extents(msp), (0.0, 0.0, 100.0, 100.0))

    def test_two_real_views_side_by_side_are_both_kept(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _sheet(msp)
        _sheet(msp, x0=1000)
        xmin, _, xmax, _ = plot_extents(msp)
        self.assertEqual((xmin, xmax), (0.0, 1100.0))

    def test_empty_layout_has_no_extents(self):
        self.assertIsNone(plot_extents(ezdxf.new().modelspace()))


class EscapedTextTests(unittest.TestCase):
    def test_text_codes_print_as_characters(self):
        doc = ezdxf.new()
        label = doc.modelspace().add_text("\\U+5E26\\U+7535\\U+5916\\U+9650")
        _prepare_plot_text(doc)
        self.assertEqual(label.dxf.text, "带电外限")

    def test_proxy_text_is_decoded_while_drawing(self):
        from ezdxf.addons.drawing import Frontend

        drawn = []
        frontend_class = _plot_frontend()
        virtual = Text.new(dxfattribs={"text": "\\U+4E2D\\U+6027\\U+70B9 1.2/50μs"})
        with mock.patch.object(Frontend, "draw_text_entity_2d",
                               lambda self, entity, properties: drawn.append(entity.dxf.text)):
            frontend_class.draw_text_entity_2d(frontend_class.__new__(frontend_class), virtual, None)
        self.assertEqual(drawn, ["中性点 1.2/50µs"])


if __name__ == "__main__":
    unittest.main()
