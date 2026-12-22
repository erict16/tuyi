import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ezdxf

from backend.cli import build_parser
from backend.drawings import extract_bundle, translate_rows, apply_translation_map
from backend.protection import DEFAULT, Protection
from backend.translator import CADChineseTranslator
from backend.verify import source_text


class ProtectionTests(unittest.TestCase):
    def test_industrial_codes(self):
        codes = """Dyn11 YNd11 YNyn0 Yy0 Dd0 ONAN ONAF OFAF ODAF KNAN LI75AC35
        Q235B Q345R 304 316L 30Q130 27QG100 23ZH90 T2 H62 45# 40Cr 1Cr18Ni9Ti
        KM1 KA2 QF1 TC1 TV2 WTI OTI PRD X1:12 XT1-3 KVVP-4×2.5 YJV-3×95
        SFZ11-50000/110 SCB13-1000/10 M12×40 Φ25±0.05 Ø120 R15 Ra3.2 1:10 4-Ø18"""
        for code in codes.split():
            with self.subTest(code=code):
                self.assertTrue(DEFAULT.whole(code))
                self.assertEqual(DEFAULT.tokens("参考" + code), [code])
        self.assertTrue(DEFAULT.whole("杨建琴"))
        self.assertFalse(DEFAULT.whole("高压套管"))
        self.assertFalse(source_text("IEC 60076-1", "en"))
        self.assertTrue(source_text("IEC 60076-1 rating", "en"))

    def test_standards(self):
        for prefix in "GB/T GB JB/T DL/T NB/T IEC IEEE ISO DIN EN ASTM ASME ANSI UL JIS".split():
            self.assertTrue(DEFAULT.whole(prefix + " 1094.1-2013"))
        for code in ["ASTM A36", "ASME B16.5", "JIS G 3101", "IEEE C57.12.00"]:
            self.assertEqual(DEFAULT.tokens("按" + code + "要求试验"), [code])

    def test_custom_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "rules.txt"
            f.write_text("# note\nliteral:A+B\n厂牌[甲乙]\n", "utf8")
            args = build_parser().parse_args(["extract", "a.dxf", "--protect-file", str(f),
                "--protect-regex", "品牌", "--protect-regex", "甲方", "--no-protect-codes"])
            rules = Protection(not args.no_protect_codes, args.protect_regex, args.protect_file)
            self.assertEqual(rules.tokens("品牌A+B厂牌甲甲方Q235B"), ["品牌", "A+B", "厂牌甲", "甲方"])
            self.assertFalse(rules.whole("ONAN"))

    def test_disabled_rules_reach_extraction(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.dxf"
            doc = ezdxf.new()
            doc.modelspace().add_text("ONAN")
            doc.saveas(path)
            self.assertFalse(extract_bundle(path, mode="en_to_zh")["items"])
            rows = extract_bundle(path, mode="en_to_zh", protection=Protection(False))["items"]
            self.assertEqual(rows[0]["source"], "ONAN")

    def test_provider_never_receives_tokens(self):
        with patch.object(CADChineseTranslator, "has_mt", return_value=True), \
             patch.object(CADChineseTranslator, "translate_text", return_value="test") as mt:
            rows = translate_rows([dict(source="按GB/T 1094.1要求试验")], use_glossary=False)
            self.assertEqual(rows["items"][0]["target"], "test GB/T 1094.1 test")
            self.assertEqual([c.args[0] for c in mt.call_args_list], ["按", "要求试验"])

    def test_bundle_and_manual_map(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.dxf"
            doc = ezdxf.new()
            doc.modelspace().add_text("油箱材质Q235B")
            doc.saveas(path)
            item = extract_bundle(path)["items"][0]
            self.assertEqual(item["protected_tokens"], ["Q235B"])
            terms = path.with_suffix(".json")
            terms.write_text('{"油箱材质Q235B":"steel Q235C"}', "utf8")
            with self.assertRaisesRegex(ValueError, "Q235B"):
                apply_translation_map(path, terms, output_dir=tmp)
