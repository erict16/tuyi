import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageOps
from unittest.mock import patch

import ezdxf

from backend.drawings import _prepare_plot_text
from backend.styles import rewrite_shx_styles
from ezdxf.fonts import fonts


class FontTests(unittest.TestCase):
    def font(self, lang, override="auto"):
        doc = ezdxf.new()
        style = doc.styles.add("label", font="txt.shx")
        rewrite_shx_styles(doc, target_lang=lang, font_override=override)
        return style.dxf.font

    def test_cjk_and_override(self):
        for lang in ("zh-Hans", "zh-Hant", "ja", "ko"):
            self.assertEqual(self.font(lang), "NotoSansSC-Regular.otf")
        self.assertEqual(self.font("ja", "custom.ttf"), "custom.ttf")

    def test_latin_and_cyrillic(self):
        with patch.object(fonts.font_manager, "has_font", side_effect=lambda f: f.startswith("Liberation")):
            for lang in ("ru", "vi", "es", "en", "uk", "tr", "el"):
                self.assertEqual(self.font(lang), "LiberationSans-Regular.ttf")

    def test_signature_writeback_and_plot(self):
        from backend.drawings import apply_translation_map, export_pdf

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = ezdxf.new()
            doc.styles.get("Standard").dxf.font = "txt.shx"
            space = doc.modelspace()
            space.add_text("沈  旭")
            space.add_text("变压器", dxfattribs={"insert": (0, 20)})
            doc.saveas(root / "in.dxf")
            mapping = root / "terms.json"
            mapping.write_text('{"变压器":"Transformer"}', encoding="utf8")
            result = apply_translation_map(root / "in.dxf", mapping, output_dir=tmp,
                                           font_override="arial.ttf", mode="zh_to_en")
            doc = ezdxf.readfile(result["path"])
            signature, latin = doc.modelspace().query("TEXT")
            self.assertEqual(signature.dxf.text, "沈  旭")
            self.assertEqual(signature.dxf.style, "TUYI_CJK")
            self.assertEqual(latin.dxf.style, "Standard")
            face = doc.styles.get(signature.dxf.style).dxf.font
            self.assertEqual(face, "NotoSansSC-Regular.otf")
            self.assertTrue(set(map(ord, "沈旭")) <= fonts.font_manager.get_ttf_font(face).getBestCmap().keys())
            # Simulate an older output still using Arial. Isolate the signature
            # so two horizontal dashes cannot pass the ink-height check.
            signature.dxf.style = "Standard"
            doc.modelspace().delete_entity(latin)
            doc.saveas(root / "old.dxf")
            proof = export_pdf(str(root / "old.dxf"), str(root / "proof.pdf"), appearance="黑白", png_dpi=96)
            self.assertTrue(Path(proof["path"]).read_bytes().startswith(b"%PDF"))
            with Image.open(proof["png"][0]) as image:
                left, top, right, bottom = ImageOps.invert(image.convert("L")).getbbox()
                self.assertGreater(bottom - top, (right - left) * .2)

    def test_symbols(self):
        doc = ezdxf.new()
        text = doc.modelspace().add_text("ØΦ±°µμΩ△∠≤≥×²³□")
        _prepare_plot_text(doc)
        if text.dxf.style == "Standard":
            self.skipTest("no full engineering symbol font")
        face = doc.styles.get(text.dxf.style).dxf.font
        font = fonts.font_manager.get_ttf_font(face)
        self.assertTrue(set(map(ord, text.dxf.text)) <= set(font.getBestCmap()))
