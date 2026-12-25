"""Regression tests for v0.4.1 fixes (GitHub Issue #35)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import ezdxf

import backend.drawings as drawings
from backend.drawings import (
    _prepare_plot_text,
    apply_translation_map,
    export_pdf,
    extract_bundle,
    translate_drawing,
)
from backend.protection import DEFAULT
from backend.text_layout import _cell
from tests.test_switch_print import _pdf_colors, _near

REPO = Path(__file__).resolve().parents[1]


class EditableImportTests(unittest.TestCase):
    def test_tuyi_import_outside_repo_root(self):
        with tempfile.TemporaryDirectory() as outside:
            code = (
                f"import sys; sys.path.insert(0, {str(REPO)!r}); "
                "import tuyi; import backend.cli; print('OK')"
            )
            res = subprocess.run(
                [sys.executable, "-c", code],
                cwd=outside,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("OK", res.stdout)


class MonochromeMaskTests(unittest.TestCase):
    def test_bw_pdf_keeps_mtext_background_mask_white(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dxf = root / "masked.dxf"
            doc = ezdxf.new("R2010")
            msp = doc.modelspace()
            msp.add_line((0, 0), (100, 0))
            m1 = msp.add_mtext("10.80 m", dxfattribs={"insert": (10, 10), "char_height": 3.0})
            m1.set_bg_color(None, scale=1.5)  # bg_fill = 3 (canvas color)
            m2 = msp.add_mtext("<0.1H", dxfattribs={"insert": (50, 10), "char_height": 3.0})
            m2.set_bg_color(2, scale=1.5)  # bg_fill = 1 (custom ACI color)
            doc.saveas(dxf)

            pdf = root / "masked.pdf"
            res = export_pdf(str(dxf), str(pdf), appearance="黑白", png_dpi=150)
            self.assertTrue(Path(res["path"]).is_file())
            fills, _strokes = _pdf_colors(pdf)
            # Background masks must stay white, not turn into black filled polygons.
            white_fills = [c for c in fills if _near(c, (1.0, 1.0, 1.0))]
            self.assertGreaterEqual(len(white_fills), 2, fills)
            # Check rendered PNG around m1/m2 is NOT a solid black block (>50% white pixels).
            from PIL import Image
            img = Image.open(res["png"][0]).convert("L")
            pixels = list(img.getdata())
            white_ratio = sum(1 for p in pixels if p > 240) / len(pixels)
            self.assertGreater(white_ratio, 0.90)


class SymbolFontFallbackTests(unittest.TestCase):
    def test_mixed_cjk_and_engineering_symbols_pick_full_coverage_font(self):
        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        t1 = msp.add_text("温度 ≤ 105℃", dxfattribs={"insert": (0, 0), "height": 2.5})
        t2 = msp.add_text("面积 ≥ 84 ㎡", dxfattribs={"insert": (0, 10), "height": 2.5})
        t3 = msp.add_text("偏差 ≠ 0 约 ≈ 1", dxfattribs={"insert": (0, 20), "height": 2.5})
        _prepare_plot_text(doc)
        # On platforms with a full-coverage system font (macOS Arial Unicode / STHeiti,
        # Windows msyh / simsun, Linux NotoSansCJK), style should switch away from TUYI_CJK.
        from backend.drawings import _symbol_style
        if _symbol_style(doc, "温度 ≤ 105℃"):
            for ent in (t1, t2, t3):
                self.assertTrue(ent.dxf.style.startswith("TUYI_SYMBOL"), ent.dxf.style)


class PerformanceTests(unittest.TestCase):
    def test_apply_translation_map_reads_dxf_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dxf = root / "sample.dxf"
            doc = ezdxf.new("R2010")
            doc.modelspace().add_text("平面布置图", dxfattribs={"insert": (0, 0), "height": 2.5})
            doc.saveas(dxf)
            tmap = root / "map.json"
            tmap.write_text(json.dumps({"平面布置图": "Floor Plan"}, ensure_ascii=False), encoding="utf-8")

            with patch("backend.drawings._read_dxf", wraps=drawings._read_dxf) as spy:
                res = apply_translation_map(str(dxf), str(tmap), output_dir=str(root / "out"))
            self.assertEqual(spy.call_count, 1)
            self.assertTrue(Path(res["path"]).is_file())

    def test_extract_bundle_fast_skips_cell_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dxf = root / "grid.dxf"
            doc = ezdxf.new("R2010")
            msp = doc.modelspace()
            msp.add_line((0, 0), (40, 0))
            msp.add_line((0, 6), (40, 6))
            msp.add_line((0, 0), (0, 6))
            msp.add_line((40, 0), (40, 6))
            msp.add_text("平面布置图", dxfattribs={"insert": (2, 2), "height": 2.5})
            doc.saveas(dxf)

            normal = extract_bundle(str(dxf), fast=False)
            fast = extract_bundle(str(dxf), fast=True)
            self.assertIn("cell_width", normal["items"][0])
            self.assertNotIn("cell_width", fast["items"][0])
            self.assertIn("proxy_warnings", fast)
            self.assertIn("xrefs", fast)

    def test_indexed_cell_lookup_is_fast_on_many_segments(self):
        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        # 2,000 horizontal/vertical lines + 200 text entities far from tables
        for i in range(1000):
            y = float(i * 20)
            msp.add_line((0, y), (500, y))
            msp.add_line((float(i), 0), (float(i), 500))
        texts = [msp.add_text(f"Label {i}", dxfattribs={"insert": (600, i * 10), "height": 2.5}) for i in range(200)]
        cache = {}
        start = time.monotonic()
        for ent in texts:
            _cell(ent, 2.5, cache)
        elapsed = time.monotonic() - start
        self.assertLess(elapsed, 2.0)


class ProtectionFalsePositiveTests(unittest.TestCase):
    def test_issue_35_en_to_zh_cases_pass(self):
        cases = [
            ("%%USCHEMATIC OF ABC-123", "%%UABC-123 原理图"),
            ("TYPICAL 24 VOLTS DC", "典型 24V DC"),
            ("AREA 84 M2", "面积 84 m²"),
            ("AREA 84 M2", "面积 84 ㎡"),
            ("BOLT M.10", "M10 螺栓"),
            ("24-HOUR STANDBY", "24 小时备用"),
            ("3-PHASE TRANSFORMER", "3 相变压器"),
        ]
        for src, tgt in cases:
            with self.subTest(src=src, tgt=tgt):
                DEFAULT.check(src, tgt)

    def test_real_corruption_still_rejected(self):
        bad = [
            ("%%USCHEMATIC OF ABC-123", "%%UABC-124 原理图"),
            ("TYPICAL 24 VOLTS DC", "典型 240V DC"),
            ("油箱材质Q235B", "Tank material Q235C"),
            ("24-HOUR STANDBY", "12 小时备用"),
        ]
        for src, tgt in bad:
            with self.subTest(src=src, tgt=tgt):
                with self.assertRaises(ValueError):
                    DEFAULT.check(src, tgt)


class KeepNameTests(unittest.TestCase):
    def test_keep_name_preserves_filename_in_output_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src_dir = root / "in"
            out_dir = root / "out"
            src_dir.mkdir()
            dxf = src_dir / "main_plan.dxf"
            doc = ezdxf.new("R2010")
            doc.modelspace().add_text("平面布置图", dxfattribs={"insert": (0, 0), "height": 2.5})
            doc.saveas(dxf)

            res = translate_drawing(str(dxf), mode="zh_to_en", output_dir=str(out_dir), keep_name=True, provider="off")
            self.assertEqual(Path(res["path"]).name, "main_plan.dxf")

            tmap = root / "map.json"
            tmap.write_text(json.dumps({"平面布置图": "Floor Plan"}, ensure_ascii=False), encoding="utf-8")
            out_dir2 = root / "out2"
            res2 = apply_translation_map(str(dxf), str(tmap), output_dir=str(out_dir2), keep_name=True)
            self.assertEqual(Path(res2["path"]).name, "main_plan.dxf")

            # Same directory must still refuse to overwrite source.
            res3 = apply_translation_map(str(dxf), str(tmap), output_dir=str(src_dir), keep_name=True)
            self.assertNotEqual(Path(res3["path"]).resolve(), dxf.resolve())


if __name__ == "__main__":
    unittest.main()
