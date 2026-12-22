import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.translator import CADChineseTranslator, apply_builtin_glossary, load_yaml_data


class DomainTests(unittest.TestCase):
    def test_packs(self):
        for pack, minimum in (("transformer", 420), ("electrical", 200), ("mechanical", 200)):
            data = load_yaml_data(f"glossaries/{pack}_zh_to_en.yaml")
            self.assertGreaterEqual(len(data["context_zh_to_en"]), minimum)
            if pack == "transformer":
                self.assertEqual(data["nameplate_abbreviations"]["绕组温度计"], "WTI")

    def test_stack(self):
        t = CADChineseTranslator()
        apply_builtin_glossary(t, "transformer,electrical")
        self.assertEqual(t.glossary_hit("热点温升", "zh_to_en"), "hot-spot temperature rise")
        self.assertEqual(t.glossary_hit("端子排", "zh_to_en"), "terminal block")

    def test_custom_and_locked(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, TUYI_GLOSSARY_DIR=tmp):
            t = CADChineseTranslator()
            f = Path(tmp) / "project.json"
            f.write_text('{"样机名称":"prototype","有载分接开关":"wrong"}', "utf8")
            (Path(tmp) / "a.yaml").write_text("工厂编号: plant code", "utf8")
            apply_builtin_glossary(t, "transformer," + str(f))
            self.assertEqual(t.glossary_hit("样机名称", "zh_to_en"), "prototype")
            for pack in ("all", "switch," + str(f)):
                apply_builtin_glossary(t, pack)
                self.assertEqual(t.glossary_hit("有载分接开关", "zh_to_en"), "OLTC")
                if pack == "all":
                    self.assertEqual(t.glossary_hit("工厂编号", "zh_to_en"), "plant code")
                    self.assertEqual(t.glossary_hit("样机名称", "zh_to_en"), "prototype")
