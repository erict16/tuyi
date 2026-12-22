import unittest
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

    def test_symbols(self):
        doc = ezdxf.new()
        text = doc.modelspace().add_text("ØΦ±°µμΩ△∠≤≥×²³□")
        _prepare_plot_text(doc)
        if text.dxf.style == "Standard":
            self.skipTest("no full engineering symbol font")
        face = doc.styles.get(text.dxf.style).dxf.font
        font = fonts.font_manager.get_ttf_font(face)
        self.assertTrue(set(map(ord, text.dxf.text)) <= set(font.getBestCmap()))
