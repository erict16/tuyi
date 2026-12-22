"""Translated labels in table cells fit the cell, and a table column keeps one size.

Real case: WSLII-800D OCTC outline for MEE (Nov 2026). The voltage table header
ran into the next cell, 「对地 / 相间 / 触头间」 came out as one large and three
tiny labels, and μ and □ printed as gaps.
"""
import unittest

import ezdxf
from ezdxf.fonts import fonts

from backend.styles import register_cjk_font
from backend.text_layout import fit_translated_labels


def _grid(msp, xs, ys):
    for x in xs:
        msp.add_line((x, ys[0]), (x, ys[-1]))
    for y in ys:
        msp.add_line((xs[0], y), (xs[-1], y))


def _row(entity, source, target):
    return {"handle": entity.dxf.handle, "source": source, "target": target}


class TableCellTests(unittest.TestCase):
    def setUp(self):
        if register_cjk_font() is None:
            self.skipTest("bundled font missing")
        self.font = fonts.make_font(str(register_cjk_font()), cap_height=1.0)

    def _width(self, text, height):
        return max(self.font.text_width(line) for line in text.split("\\P")) * height

    def test_header_stays_inside_its_cell_even_when_its_box_spans_the_row(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _grid(msp, [0, 100, 200], [0, 30])
        target = "Power-frequency withstand voltage (50 Hz, 1 min)"
        # The MTEXT box is wider than the cell, as in the engineer's table.
        header = msp.add_mtext(target, dxfattribs={
            "insert": (50, 15), "char_height": 8, "width": 260, "attachment_point": 5})
        fit_translated_labels(doc, [_row(header, "工频耐压（50Hz,1min）", target)])
        self.assertIn("\\P", header.text)
        self.assertLessEqual(self._width(header.text, header.dxf.char_height), 100)
        self.assertEqual(header.dxf.insert, (50, 15, 0))

    def test_labels_stacked_in_one_column_share_one_size(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _grid(msp, [0, 60, 160], [0, 20, 40, 60])
        pairs = [("对地", "To earth"), ("相间", "Phase to phase"), ("触头间", "Between contacts")]
        rows = []
        for index, (source, target) in enumerate(pairs):
            label = msp.add_mtext(target, dxfattribs={
                "insert": (30, 50 - index * 20), "char_height": 9, "width": 60,
                "attachment_point": 5})
            rows.append((label, _row(label, source, target)))
        fit_translated_labels(doc, [row for _, row in rows])
        heights = {round(label.dxf.char_height, 6) for label, _ in rows}
        self.assertEqual(len(heights), 1)
        for label, _ in rows:
            self.assertLessEqual(self._width(label.text, label.dxf.char_height), 60)

    def test_title_block_text_uses_its_cell_not_the_chinese_width(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _grid(msp, [0, 40], [0, 10])
        label = msp.add_text("Checked", dxfattribs={"height": 4, "width": 0.67})
        label.set_placement((20, 5), align=ezdxf.enums.TextEntityAlignment.MIDDLE)
        fit_translated_labels(doc, [_row(label, "校 对", "Checked")])
        # 「校 对」 is narrower than "Checked", but the cell is wide enough.
        self.assertEqual(label.dxf.height, 4)
        self.assertAlmostEqual(label.dxf.width, 0.67)

    def test_free_label_near_the_frame_is_not_a_cell(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _grid(msp, [0, 400], [0, 300])
        target = "Reversing 6X5 connection diagram:"
        label = msp.add_text(target, dxfattribs={"height": 10, "insert": (100, 150)})
        fit_translated_labels(doc, [_row(label, "正反调6X5接线图：", target)])
        used = self.font.text_width(target) * label.dxf.height * label.dxf.width
        self.assertLessEqual(used, self.font.text_width("正反调6X5接线图：") * 10 + 1e-6)

    def test_heading_with_empty_space_above_goes_up_to_two_lines(self):
        doc = ezdxf.new()
        msp = doc.modelspace()
        _grid(msp, [0, 120, 240], [0, 30, 60])
        target = "Electrical data of the tap-changer built to these conditions:"
        heading = msp.add_mtext(target, dxfattribs={
            "insert": (0, 75), "char_height": 12, "width": 220, "attachment_point": 1})
        fit_translated_labels(doc, [_row(heading, "按此条件生产的开关，电气参数如下：", target)])
        self.assertIn("\\P", heading.text)
        self.assertGreater(heading.dxf.insert.y, 75)
        one_line = 220 * 0.96 / (self.font.text_width(target) * 12) * 0.9 * 12
        self.assertGreater(heading.dxf.char_height, one_line * 1.3)
        self.assertLessEqual(self._width(heading.text, heading.dxf.char_height), 220)


class LeaderLabelTests(unittest.TestCase):
    def setUp(self):
        if register_cjk_font() is None:
            self.skipTest("bundled font missing")
        self.font = fonts.make_font(str(register_cjk_font()), cap_height=1.0)

    def _leader_label(self, free_left=True):
        # Real case: 均压环 on the WSLIV-600Y outline (Nov 2026). Its MTEXT box
        # is 562 wide, so "Grading ring" grew to twice the Chinese and ran
        # across its own slanted leader; a part outline sits just above.
        doc = ezdxf.new()
        msp = doc.modelspace()
        msp.add_line((863.5, 329), (960.2, 329))       # shelf
        msp.add_line((960.2, 329), (1006.5, 418.7))    # leader
        msp.add_line((975, 399.5), (1155, 399.5))      # part outline above
        msp.add_arc((975, 419), 19.5, 90, 270)
        if not free_left:
            msp.add_line((850, 300), (850, 450))
        target = "Grading ring"
        label = msp.add_mtext(target, dxfattribs={
            "insert": (863.2, 372.2), "char_height": 35, "width": 562.3, "attachment_point": 1})
        fit_translated_labels(doc, [_row(label, "均压环", target)])
        return label

    def test_label_on_a_leader_shelf_ends_before_the_leader_and_keeps_its_size(self):
        label = self._leader_label()
        self.assertEqual(label.text, "Grading ring")
        self.assertEqual(label.dxf.char_height, 35)
        self.assertEqual(label.dxf.insert.y, 372.2)
        right = label.dxf.insert.x + self.font.text_width(label.text) * 35
        # The leader passes x = 964 at the bottom of the text band.
        self.assertLess(right, 964)
        self.assertLess(label.dxf.insert.x, 863.2)

    def test_leader_label_with_no_room_on_the_left_shrinks_instead(self):
        label = self._leader_label(free_left=False)
        self.assertGreaterEqual(label.dxf.insert.x, 850)
        lines = label.text.split("\\P")
        bottom = label.dxf.insert.x + self.font.text_width(lines[-1]) * label.dxf.char_height
        self.assertLess(bottom, 964)

    def test_note_does_not_wrap_up_into_the_note_above(self):
        # Real case: notes ① and ② on the same outline. ezdxf could not
        # measure ①'s font, so its box hung down past ②'s top and the old
        # check let ② wrap upwards right onto it.
        doc = ezdxf.new()
        msp = doc.modelspace()
        above = msp.add_mtext("Driving shaft (with gearbox)", dxfattribs={
            "insert": (116.5, 2751.5), "char_height": 39.6, "width": 200, "attachment_point": 1})
        target = "Driving shaft output direction (with gearbox)"
        note = msp.add_mtext(target, dxfattribs={
            "insert": (122.0, 2683.6), "char_height": 39.6, "width": 681.1, "attachment_point": 1})
        fit_translated_labels(doc, [_row(note, "为传动轴出轴方向（带齿轮盒）", target)])
        self.assertEqual(note.text, target)
        self.assertEqual(note.dxf.insert.y, 2683.6)
        self.assertEqual(note.dxf.insert.x, 122.0)
        self.assertEqual(above.dxf.insert.y, 2751.5)


class PlotGlyphTests(unittest.TestCase):
    def test_greek_mu_prints_as_the_micro_sign(self):
        from backend.drawings import _prepare_plot_text

        doc = ezdxf.new()
        label = doc.modelspace().add_mtext("Lightning impulse (1.2/50μs)")
        _prepare_plot_text(doc)
        self.assertEqual(label.text, "Lightning impulse (1.2/50µs)")

    def test_symbol_the_bundled_font_lacks_switches_to_arial(self):
        from backend.drawings import _SYMBOL_STYLE, _arial_ttf, _prepare_plot_text

        if _arial_ttf() is None:
            self.skipTest("no Arial on this machine")
        doc = ezdxf.new()
        latin = doc.modelspace().add_text("W□L")
        chinese = doc.modelspace().add_text("W□L型")
        _prepare_plot_text(doc)
        self.assertEqual(latin.dxf.style, _SYMBOL_STYLE)
        self.assertNotEqual(chinese.dxf.style, _SYMBOL_STYLE)


if __name__ == "__main__":
    unittest.main()
