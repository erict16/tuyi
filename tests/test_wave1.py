"""Agent-facing contracts on real DXF files and isolated settings."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import ezdxf
from ezdxf.lldxf.types import DXFTag
from PIL import Image

from backend import config
from backend.cli import main
from backend.translator import CADChineseTranslator
from backend.verify import warnings_for


class WaveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for mock in (patch.object(config, "CONFIG_PATH", self.root / "config.json"),
                     patch.object(config, "LEGACY_CONFIG_PATH", self.root / "old.json"),
                     patch.dict(os.environ, {k: v for k, v in os.environ.items()
                                             if not k.startswith(("TUYI_", "OPENAI_", "OLLAMA_", "AZURE_", "DEEPL_"))},
                                clear=True)):
            mock.start()
            self.addCleanup(mock.stop)
        self.path = self.root / "data" / "nested" / "floor.dxf"
        self.path.parent.mkdir(parents=True)
        self.doc = ezdxf.new()
        self.model = self.doc.modelspace()
        self.model.add_text("天花", height=1).set_placement((1, 1))
        self.model.add_lwpolyline([(0, 0), (12, 0), (12, 3), (0, 3)], close=True)
        self.doc.saveas(self.path)

    def cli(self, *args, code=0):
        out = io.StringIO()
        with redirect_stdout(out):
            status = main([*map(str, args), "--json"])
        self.assertEqual(status, code, out.getvalue())
        return json.loads(out.getvalue())

    def test_settings(self):
        config.LEGACY_CONFIG_PATH.write_text('{"provider":"azure"}')
        self.assertEqual(self.cli("config", "show")["provider"], "azure")
        self.assertNotIn("secret", str(self.cli("config", "set", "azure_key", "secret")))
        self.assertEqual(self.cli("config", "show", "--reveal")["azure_key"], "secret")
        with patch.dict(os.environ, {names[0]: "override" for names in config.ENV.values()}):
            for k in config.ENV:
                self.assertEqual(config.load_config()[k], "override")
            config.set_config_value("output_dir", "out")
        self.assertEqual(config.load_config()["azure_key"], "secret")
        self.assertFalse(self.cli("config", "unset", "azure_key")["azure_key"])

    def test_provider_environment(self):
        translator = CADChineseTranslator()
        with patch.dict(os.environ, DEEPL_API_KEY="from-env"), patch("deepl.Translator") as client:
            translator.configure_engine("deepl", deepl_key="")
            client.assert_called_once_with("from-env")
            self.assertTrue(translator.has_mt())
            translator.configure_engine("off")
            self.assertFalse(translator.has_mt())
        with patch.dict(os.environ, AZURE_TRANSLATOR_KEY="azure", AZURE_TRANSLATOR_REGION="east"):
            with patch.object(translator, "configure_azure") as azure:
                translator.configure_engine("azure")
                azure.assert_called_once_with("azure", "east")

    def test_offline(self):
        for provider in ("deepl", "azure", "openai"):
            result = self.cli("translate", self.path, "--offline", "--provider", provider, code=1)
            self.assertIn("Offline", result["error"])
        with patch.dict(os.environ, TUYI_OFFLINE="yes"):
            for host in ("localhost", "10.1.1.2", "172.16.1.1", "192.168.1.1", "169.254.1.1",
                         "[::1]", "node.local", "gpu.internal", "gpu"):
                config.build_engine(dict(provider="openai", openai_base=f"http://{host}/v1"))
                config.build_engine(dict(provider="ollama", ollama_host=f"http://{host}"))
            for host in ("example.com", "8.8.8.8", "localhost@example.com", "2130706433"):
                with self.assertRaises(ValueError):
                    config.build_engine(dict(provider="ollama", ollama_host=f"https://{host}"))
            result = self.cli("translate", self.path, "--provider", "off", "-o", self.root / "out.dxf")
            self.assertEqual(result["mt"], 0)

    def test_local_chat_no_probe(self):
        with patch.dict(os.environ, TUYI_OFFLINE="1", OPENAI_BASE_URL="http://gpu:8000/v1",
                        OPENAI_MODEL="local"), patch("urllib.request.OpenerDirector.open") as request:
            request.return_value.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"output"}}]}'
            for key in ("", "EMPTY", "not-needed"):
                translator = CADChineseTranslator()
                translator.configure_engine("openai", openai_key=key)
                request.assert_not_called()
                self.assertEqual(translator.mt_provider.translate_text("测试", "zh", "en"), "output")
                req = request.call_args.args[0]
                self.assertEqual(req.full_url, "http://gpu:8000/v1/chat/completions")
                self.assertEqual(req.get_header("Authorization"), f"Bearer {key}" if key else None)
                request.reset_mock()

    def test_doctor_skill_glossary(self):
        self.assertEqual(self.cli("doctor")["version"], "0.4.0")
        dest = self.cli("skill", "install", "--dir", self.root)["path"]
        self.assertEqual(Path(dest).read_text("utf8"), self.cli("skill", "show")["content"])
        self.assertTrue(self.cli("glossary", "list")["terms"])
        self.assertTrue(self.cli("glossary", "validate")["ok"])
        self.assertEqual(self.cli("glossary", "lookup", "天花")["target"], "ceiling")

    def test_bundle_tree(self):
        data = self.root / "data"
        self.doc.saveas(data / "second.dxf")
        terms = self.root / "terms.json"
        bundle = self.cli("extract", data, "--bundle", "-o", terms)
        self.assertEqual((bundle["unique"], bundle["count"]), (1, 2))
        row = bundle["items"][0]
        self.assertEqual(row["target"], "ceiling")
        self.assertGreater(row["cell_width"], 0)
        self.assertGreater(row["char_budget"], 0)
        row["target"] = "Roof"
        terms.write_text(json.dumps(bundle))
        result = self.cli("apply", data, "--map", terms, "--output-dir", self.root / "out", "--preserve-tree")
        self.assertEqual(len(result["results"]), 2)
        self.assertTrue(list((self.root / "out/nested").glob("*.dxf")))
        for item in result["results"]:
            self.assertEqual(ezdxf.readfile(item["path"]).modelspace()[0].dxf.text, "Roof")

    def test_flat_glossary_and_tables(self):
        for fmt in ("csv", "xlsx", "flat", "terms"):
            with self.subTest(fmt=fmt):
                file = self.root / ("map." + fmt)
                if fmt in ("flat", "terms"):
                    data = {"天花": "ceiling"} if fmt == "flat" else {"terms": [dict(source="天花", target="ceiling")]}
                    file.write_text(json.dumps(data))
                else:
                    self.cli("extract", self.path, "--format", fmt, "-o", file)
                dest = self.root / (fmt + ".dxf")
                self.cli("apply", self.path, "--map", file, "-o", dest)
                self.assertEqual(ezdxf.readfile(dest).modelspace()[0].dxf.text, "ceiling")
                self.assertTrue(self.cli("verify", dest)["ok"])

    def test_warnings_and_collisions(self):
        self.doc.add_xref_def("missing.dwg", "xref")
        self.model.add_text("Long English label", height=1).set_placement((10, 1))
        self.model.add_text("Another", height=1).set_placement((11, 1))
        self.doc.saveas(self.path)
        result = self.cli("verify", self.path, code=1)
        self.assertEqual(result["leftover_source"][0]["text"], "天花")
        self.assertFalse(result["xref_warnings"][0]["resolved"])
        self.assertEqual({r["kind"] for r in result["layout_collisions"]}, {"overlap", "line"})
        self.assertTrue(self.cli("extract", self.path)["xrefs"])
        proxy = self.model.new_entity("ACAD_PROXY_ENTITY", {})
        proxy.acdb_proxy_entity = [DXFTag(1, "中文说明")]
        self.assertEqual(warnings_for(self.doc, self.path, "zh")[0][0]["text"], "中文说明")

    def test_png(self):
        result = self.cli("pdf", self.path, "--png", "-o", self.root / "floor.pdf")
        self.assertTrue(Path(result["path"]).read_bytes().startswith(b"%PDF"))
        with Image.open(result["png"][0]) as img:
            self.assertAlmostEqual(img.info["dpi"][0], 180, places=1)


    def test_filters_and_visibility(self):
        layer = self.doc.layers.add("HIDDEN")
        layer.off()
        self.model.add_text("图例", dxfattribs={"layer": "HIDDEN"})
        block = self.doc.blocks.new("unused")
        block.add_text("不显示")
        used = self.doc.blocks.new("used")
        used.add_text("接地")
        self.model.add_blockref("used", (30, 30))
        self.doc.saveas(self.path)
        result = self.cli("extract", self.path, "--no-blocks", "--exclude-layers", "HIDDEN")
        self.assertEqual([row["source"] for row in result["items"]], ["天花"])
        result = self.cli("extract", self.path, "--include-off", "--layers", "HIDDEN")
        self.assertEqual(result["items"][0]["source"], "图例")
        qa = self.cli("verify", self.path, code=1)
        self.assertEqual({r["text"] for r in qa["leftover_source"]}, {"天花", "接地"})

    def test_dimensions_and_tree_translation(self):
        dim = self.model.add_linear_dim(base=(0, 7), p1=(0, 5), p2=(10, 5))
        dim.dimension.dxf.text = "接地"
        self.doc.saveas(self.path)
        rows = self.cli("extract", self.path, "--no-dims")["items"]
        self.assertEqual([r["source"] for r in rows], ["天花"])
        result = self.cli("translate", self.root / "data", "--provider", "off",
                          "--output-dir", self.root / "translated", "--preserve-tree")
        dest = Path(result["path"])
        self.assertEqual(dest.parent.name, "nested")
        self.assertEqual(ezdxf.readfile(dest).modelspace().query("DIMENSION").first.dxf.text, "grounding")

