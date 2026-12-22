import json
import socket
import time
import unittest
import tempfile
import ezdxf
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from ezdxf.lldxf.types import DXFTag

from backend.providers.azure import AzureFreeQuotaExceededError, AzureTranslator, AzureTranslatorError
from backend.providers.base import TranslationProviderError
from backend.providers.deepl_provider import DeepLProvider
from backend.providers.ollama import OllamaProvider, ollama_reachable
from backend.providers.openai_compat import OpenAICompatProvider, openai_reachable
from backend.language_assets import LanguageAssets
from backend.drawings import translate_rows, build_output_name
from backend.translator import builtin_terms
from backend.config import load_config
from backend import translator
from backend.translator import CADChineseTranslator, decode_oda_mbcs_escapes, output_prefix


class TranslationModeTests(unittest.TestCase):
    def setUp(self):
        self.assets_tmp = tempfile.TemporaryDirectory()
        self.assets = LanguageAssets(f"{self.assets_tmp.name}/assets.sqlite3")
        self.assets_patch = patch("backend.translator.LanguageAssets", return_value=self.assets)
        self.assets_patch.start()

    def tearDown(self):
        self.assets_patch.stop()
        self.assets_tmp.cleanup()

    def test_azure_uses_v3_request_and_language_codes(self):
        class Response:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self): return b'[{"translations":[{"text":"cement structure"}]}]'

        with patch("backend.providers.azure.urllib.request.urlopen", return_value=Response()) as open_url:
            self.assertEqual(AzureTranslator("key", "eastus").translate_text("水泥结构", "zh-cn", "en-us"), "cement structure")
        request = open_url.call_args.args[0]
        self.assertIn("from=zh-Hans", request.full_url)
        self.assertIn("to=en", request.full_url)
        self.assertEqual(request.headers["Ocp-apim-subscription-region"], "eastus")

    def test_azure_f0_quota_error_is_not_retryable(self):
        error = HTTPError("https://example.test", 403, "Forbidden", None, BytesIO(b'{"error":{"code":403001,"message":"quota exceeded"}}'))
        with patch("backend.providers.azure.urllib.request.urlopen", side_effect=error):
            with self.assertRaisesRegex(AzureFreeQuotaExceededError, "免费额度已用尽") as raised:
                AzureTranslator("key").translate_text("文本", "zh-cn", "fr")
        error.close()
        self.assertFalse(raised.exception.retryable)

    def test_azure_invalid_request_and_key_are_not_retryable(self):
        for status in (400, 401, 403):
            error = HTTPError("https://example.test", status, "Request failed", None, BytesIO(b'{"error":{"code":400000,"message":"invalid"}}'))
            with patch("backend.providers.azure.urllib.request.urlopen", side_effect=error):
                with self.assertRaises(AzureTranslatorError) as raised:
                    AzureTranslator("key").translate_text("文本", "zh-cn", "fr")
            error.close()
            self.assertFalse(raised.exception.retryable)

    def test_deepl_language_pairs_and_output_prefixes(self):
        translator = CADChineseTranslator()
        expected = {
            "zh_to_fr": ("zh-cn", "fr", "fr"),
            "fr_to_zh": ("fr", "zh-cn", "zh"),
            "zh_to_en": ("zh-cn", "en-us", "en"),
            "en_to_zh": ("en", "zh-cn", "zh"),
        }
        for mode, (source, target, prefix) in expected.items():
            self.assertEqual((translator.language_configs[mode]["source"], translator.language_configs[mode]["target"]), (source, target))
            self.assertEqual(output_prefix(mode), prefix)
            self.assertTrue(build_output_name(mode, "drawing").startswith(f"{prefix}_drawing_"))

    def test_chinese_to_english_keeps_deepl_english_variant(self):
        calls = []

        class Translator:
            def translate_text(self, text, **kwargs):
                calls.append(kwargs)
                return SimpleNamespace(text="cement structure")

        translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
        translator.deepl_translator = Translator()
        self.assertEqual(translator.translate_text("水泥结构", "zh_to_en"), "cement structure")
        self.assertEqual(calls, [{"source_lang": "ZH", "target_lang": "EN-US"}])

    def test_glossary_bypasses_deepl_for_exact_cad_labels(self):
        class Translator:
            def translate_text(self, *args, **kwargs):
                raise AssertionError("exact glossary entries must not call DeepL")

        translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
        translator.deepl_translator = Translator()
        self.assertEqual(translator.translate_text("天花", "zh_to_fr"), "plafond")
        self.assertEqual(translator.translate_text("PLAFOND", "fr_to_zh"), "天花")
        self.assertEqual(translator.translate_text("剪力墙", "zh_to_fr"), "voile de contreventement")
        self.assertEqual(translator.translate_text("VOILE DE CONTREVENTEMENT", "fr_to_zh"), "剪力墙")
        self.assertEqual(translator.translate_text("LOCAL INFORMATIQUE", "fr_to_zh"), "计算机房")
        self.assertEqual(translator.translate_text("天花图", "zh_to_en"), "reflected ceiling plan")
        self.assertEqual(translator.translate_text("CABLE TRAY", "en_to_zh"), "桥架")
        self.assertEqual(translator.translate_text("OUVERTURE", "fr_to_zh"), "开洞")
        self.assertEqual(translator.translate_text("ALIMENTATION", "fr_to_zh", "ELEC-CFO"), "供电")
        self.assertEqual(translator.translate_text("ALIMENTATION", "fr_to_zh", "PLOMB-EAU"), "供水")
        self.assertEqual(translator.translate_text("alimentation en eau", "fr_to_zh"), "供水")
        self.assertEqual(translator.translate_text("alimentation de secours", "fr_to_zh"), "应急电源")
        self.assertEqual(translator.translate_text("trémie d'escalier", "fr_to_zh"), "楼梯洞口")
        self.assertEqual(translator.translate_text("墙体开洞", "zh_to_fr"), "ouverture de mur")
        self.assertEqual(translator.translate_text("楼板开洞", "zh_to_en"), "floor opening")
        self.assertEqual(translator.translate_text("WALL OPENING", "en_to_zh"), "墙体开洞")
        self.assertEqual(translator.translate_text("POWER SUPPLY", "en_to_zh"), "供电")
        self.assertEqual(translator.translate_text("安装高度", "zh_to_en"), "installation height")
        self.assertEqual(translator.translate_text("墙体拆除图", "zh_to_en"), "wall demolition plan")
        self.assertEqual(translator.translate_text("材料表", "zh_to_en"), "bill of materials")
        self.assertEqual(translator.translate_text("INSTALLATION HEIGHT", "en_to_zh"), "安装高度")

    def test_visible_anonymous_table_block_is_scanned_without_full_block_option(self):
        doc = ezdxf.new()
        table_block = doc.blocks.new_anonymous_block("T")
        table_block.add_text("墙体拆除图")
        cad_translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)

        items = cad_translator.extract_text_entities(doc, "zh_to_fr", include_blocks=False)

        self.assertTrue(any(item["original_text"] == "墙体拆除图" for item in items))

    def test_dimension_override_text_is_collected_but_placeholder_is_not(self):
        class Dimension:
            def __init__(self, text):
                self.dxf = SimpleNamespace(text=text, layer="0")

            def dxftype(self):
                return "DIMENSION"

        cad_translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
        layout = SimpleNamespace(name="Model")
        self.assertEqual(
            [item["original_text"] for item in cad_translator.collect_entity_text_items(Dimension("安装高度"), layout)],
            ["安装高度"],
        )
        self.assertEqual(cad_translator.collect_entity_text_items(Dimension("<>"), layout), [])

    def test_acad_table_source_text_is_collected_and_written(self):
        class XTags:
            def __init__(self):
                self.table_tags = [DXFTag(91, 1), DXFTag(302, "墙体拆除图"), DXFTag(302, "Layout 1")]

            def get_subclass(self, name):
                if name != "AcDbTable":
                    raise KeyError(name)
                return self.table_tags

        class Table:
            def __init__(self):
                self.dxf = SimpleNamespace(layer="0")
                self.xtags = XTags()

            def dxftype(self):
                return "ACAD_TABLE"

        cad_translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
        table = Table()
        layout = SimpleNamespace(name="Layout1")
        items = cad_translator.collect_entity_text_items(table, layout)
        self.assertEqual([item["original_text"] for item in items], ["墙体拆除图", "Layout 1"])
        cad_translator.write_back_translation(table, "plan de demolition des murs", items[0]["field"])
        self.assertEqual(table.xtags.table_tags[1].value, "plan de demolition des murs")

    def test_oda_legacy_mbcs_text_is_decoded_before_translation_filtering(self):
        self.assertEqual(decode_oda_mbcs_escapes(r"\M+5C6BD\M+5C3E6"), "平面")
        self.assertEqual(decode_oda_mbcs_escapes(r"r\M+5A8A6serv\M+5A8A6"), "réservé")

        cad_translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
        entity = SimpleNamespace(dxf=SimpleNamespace(text=r"\M+5C6BD\M+5C3E6", layer="0"), dxftype=lambda: "TEXT")
        items = cad_translator.collect_entity_text_items(entity, SimpleNamespace(name="Layout1"))
        self.assertEqual(items[0]["original_text"], "平面")

    def test_builtin_yaml_glossaries_are_exposed_read_only(self):
        terms = builtin_terms()
        self.assertTrue(any(term["mode"] == "zh_to_fr" and term["source"] == "天花" for term in terms))
        self.assertEqual({term["scope"] for term in terms}, {"builtin"})

    def test_provider_failure_is_not_reported_as_a_translation(self):
        class Translator:
            def translate_text(self, *args, **kwargs):
                raise OSError("network unavailable")

        with tempfile.TemporaryDirectory() as tmp:
            translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
            translator.language_assets = LanguageAssets(f"{tmp}/assets.sqlite3")
            translator.deepl_translator = Translator()
            with self.assertRaises(RuntimeError) as raised:
                translator.translate_text("水泥结构", "zh_to_en")
            self.assertEqual(str(raised.exception), "DeepL 翻译失败")
            self.assertNotIn("unavailable", str(raised.exception))

    def test_provider_errors_stay_chinese(self):
        with patch("backend.providers.deepl_provider.deepl.Translator", side_effect=OSError("auth failed")):
            with self.assertRaises(TranslationProviderError) as raised:
                DeepLProvider("key")
        self.assertEqual(str(raised.exception), "DeepL 初始化失败")
        self.assertNotIn("auth", str(raised.exception))

        with patch("backend.providers.deepl_provider.deepl.Translator"):
            deepl_p = DeepLProvider("key")
        deepl_p.client.translate_text = lambda *args, **kwargs: (_ for _ in ()).throw(OSError("network unavailable"))
        with self.assertRaises(TranslationProviderError) as raised:
            deepl_p.translate_text("天花", "zh-Hans", "en-US")
        self.assertEqual(str(raised.exception), "DeepL 翻译失败")
        self.assertNotIn("network", str(raised.exception))

        with patch("backend.providers.azure.urllib.request.urlopen", side_effect=OSError("timed out")):
            with self.assertRaises(AzureTranslatorError) as raised:
                AzureTranslator("key").translate_text("文本", "zh-cn", "fr")
        self.assertEqual(str(raised.exception), "Azure Translator 请求失败")
        self.assertNotIn("timed", str(raised.exception))

        error = HTTPError("https://example.test", 400, "Request failed", None, BytesIO(b'{"error":{"code":400000,"message":"invalid"}}'))
        with patch("backend.providers.azure.urllib.request.urlopen", side_effect=error):
            with self.assertRaises(AzureTranslatorError) as raised:
                AzureTranslator("key").translate_text("文本", "zh-cn", "fr")
        error.close()
        self.assertEqual(str(raised.exception), "Azure Translator 请求失败")
        self.assertNotIn("invalid", str(raised.exception))

        with patch("backend.providers.ollama.urllib.request.urlopen", side_effect=OSError("connection refused")):
            with self.assertRaises(TranslationProviderError) as raised:
                OllamaProvider().translate_text("天花", "zh-Hans", "en")
        self.assertEqual(str(raised.exception), "Ollama 请求失败")
        self.assertNotIn("refused", str(raised.exception))

        http = HTTPError("http://127.0.0.1:11434/api/chat", 500, "Server Error", None, BytesIO(b'{"error":"model not found"}'))
        with patch("backend.providers.openai_compat.urllib.request.urlopen", side_effect=http):
            with self.assertRaises(TranslationProviderError) as raised:
                OpenAICompatProvider("key", "https://api.example.test/v1").translate_text("天花", "zh-Hans", "en")
        http.close()
        self.assertEqual(str(raised.exception), "OpenAI 兼容接口失败")
        self.assertNotIn("model not found", str(raised.exception))

    def test_azure_f0_quota_error_reaches_the_queue(self):
        translator = CADChineseTranslator(log_callback=lambda *args, **kwargs: None)
        translator.configure_azure("key")
        with patch.object(translator.azure_translator, "translate_text", side_effect=AzureFreeQuotaExceededError("Azure Translator F0 免费额度已用尽")):
            with self.assertRaises(AzureFreeQuotaExceededError):
                translator.translate_text("水泥结构", "zh_to_en")

    def test_write_back_failure_is_not_silenced(self):
        class UnsupportedEntity:
            def dxftype(self):
                return "LINE"

        logs = []
        translator = CADChineseTranslator(log_callback=lambda message, level="INFO": logs.append(message))
        with self.assertRaises(ValueError):
            translator.write_back_translation(UnsupportedEntity(), "translated")
        joined = "\n".join(str(line) for line in logs)
        self.assertTrue(any("写回失败" in str(line) for line in logs), logs)
        self.assertNotIn("Traceback", joined)
        self.assertNotIn('File "', joined)

    def test_translate_cad_file_save_fail_is_chinese(self):
        logs = []
        cad = CADChineseTranslator(log_callback=lambda message, level="INFO": logs.append(message))
        with tempfile.TemporaryDirectory() as tmp:
            dxf = Path(tmp) / "ok.dxf"
            doc = ezdxf.new("R2010")
            doc.modelspace().add_text("天花图", dxfattribs={"insert": (0, 0)})
            doc.saveas(dxf)
            out = Path(tmp) / "out.dxf"
            with patch("backend.translator.atomic_output_path", side_effect=OSError("No space left on device")):
                with self.assertRaises(ValueError) as raised:
                    cad.translate_cad_file(str(dxf), str(out), "zh_to_en")
        self.assertIn("文件保存失败", str(raised.exception))
        self.assertNotIn("No space", str(raised.exception))
        joined = "\n".join(str(line) for line in logs)
        self.assertIn("文件保存失败", joined)
        self.assertNotIn("No space", joined)
        self.assertNotIn("Traceback", joined)
        self.assertNotIn("OSError", joined)


GLOSSARY_ROWS = [
    {"source": "天花", "type": "TEXT", "layer": "0"},
    {"source": "这句不在术语表xyz", "type": "TEXT", "layer": "0"},
]


class EngineAndGlossaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def test_glossary_only_translate_without_key(self):
        with patch("urllib.request.urlopen") as open_url, patch("deepl.Translator") as deepl_cls:
            open_url.side_effect = AssertionError("empty-key translate must not call the network")
            deepl_cls.side_effect = AssertionError("empty-key translate must not construct DeepL")
            result = translate_rows(GLOSSARY_ROWS, mode="zh_to_en", provider="deepl", engine={})
        by_source = {item["source"]: item for item in result["items"]}
        self.assertEqual(by_source["天花"]["target"], "ceiling")
        self.assertEqual(by_source["天花"]["via"], "glossary")
        self.assertEqual(by_source["这句不在术语表xyz"]["target"], "")
        self.assertEqual(by_source["这句不在术语表xyz"]["via"], "needs_engine")
        self.assertGreaterEqual(result["glossary"], 1)
        self.assertEqual(result["mt"], 0)
        self.assertGreaterEqual(result["skipped"], 1)
        self.assertFalse(result["has_engine"])

    def test_custom_empty_url_is_not_ready_and_does_not_default_to_deepseek(self):
        with patch("backend.providers.openai_compat.urllib.request.urlopen") as open_url:
            with self.assertRaisesRegex(TranslationProviderError, "自定义接口地址") as raised:
                OpenAICompatProvider("sk-test", "")
            self.assertFalse(raised.exception.retryable)
            open_url.assert_not_called()
        engine = {"openai_key": "sk-test", "openai_base": ""}
        with patch("urllib.request.urlopen") as open_url:
            open_url.side_effect = AssertionError("empty custom URL must not call the network")
            result = translate_rows(GLOSSARY_ROWS, mode="zh_to_en", provider="openai", engine=engine)
        self.assertFalse(result["has_engine"])
        self.assertEqual(result["mt"], 0)
        self.assertTrue(any(item["target"] == "ceiling" for item in result["items"]))

    def _closed_port(self) -> int:
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        return port

    def test_openai_probe_treats_4xx_as_up_and_5xx_as_down(self):
        def fake_open(url, timeout=0):
            code = 401 if "401" in url else 503
            raise HTTPError(url, code, "err", None, BytesIO(b""))

        with patch("backend.providers.openai_compat.urllib.request.urlopen", side_effect=fake_open):
            self.assertTrue(openai_reachable("http://example.test/401/v1"))
            self.assertFalse(openai_reachable("http://example.test/503/v1"))

    def test_dead_custom_url_fails_fast_without_success(self):
        closed = f"http://127.0.0.1:{self._closed_port()}/v1"
        start = time.monotonic()
        self.assertFalse(openai_reachable(closed))
        self.assertLess(time.monotonic() - start, 3.0)

        hanging = socket.socket()
        hanging.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        hanging.bind(("127.0.0.1", 0))
        hanging.listen(1)
        hang_url = f"http://127.0.0.1:{hanging.getsockname()[1]}/v1"
        try:
            start = time.monotonic()
            self.assertFalse(openai_reachable(hang_url, timeout=2.0))
            elapsed = time.monotonic() - start
        finally:
            hanging.close()
        self.assertLess(elapsed, 4.0)

        engine = {"openai_key": "sk-test", "openai_base": closed}

        with self.assertRaisesRegex(RuntimeError, "openai 翻译失败"):
            translate_rows(GLOSSARY_ROWS, mode="zh_to_en", provider="openai", engine=engine)
        result = translate_rows(GLOSSARY_ROWS[:1], mode="zh_to_en", provider="openai", engine=engine)
        self.assertEqual(result["mt"], 0)
        self.assertEqual(result["items"][0]["target"], "ceiling")

    def test_empty_cloud_keys_skip_mt_and_do_not_call_network(self):
        with patch("urllib.request.urlopen") as url, patch("deepl.Translator") as client:
            for name in ("azure", "deepl"):
                result = translate_rows(GLOSSARY_ROWS, provider=name)
                self.assertFalse(result["has_engine"])
                self.assertEqual(result["mt"], 0)
                self.assertEqual(result["items"][0]["target"], "ceiling")
            url.assert_not_called()
            client.assert_not_called()

    def test_glossary_missing_empty_and_bad_encoding_are_calm(self):
        path = Path(self.tmp.name) / "terms.json"
        assets = LanguageAssets()
        for data, message in [(None, "不存在"), (b"", "空"), (b'{"terms":[]}', "空"),
                              ("中文".encode("gbk"), "编码"), (b"{", "无法读取")]:
            if data is not None:
                path.write_bytes(data)
            with self.assertRaisesRegex(ValueError, message):
                assets.project_info(str(path), require_terms=True)

    def test_unknown_translation_mode(self):
        with self.assertRaisesRegex(ValueError, "不支持"):
            translate_rows([], mode="unsupported")

    def test_ollama_down_is_fast_and_skips_mt(self):
        with patch("backend.providers.ollama.urllib.request.urlopen", side_effect=OSError("down")) as open_url:
            self.assertFalse(ollama_reachable("http://127.0.0.1:9"))
            self.assertLessEqual(open_url.call_args.kwargs.get("timeout", 99), 2.0)
        with patch("backend.providers.ollama.ollama_reachable", return_value=False):
            result = translate_rows(GLOSSARY_ROWS, mode="zh_to_en", provider="ollama", engine={})
        self.assertFalse(result["has_engine"])
        self.assertEqual(result["mt"], 0)
        self.assertTrue(any(item["target"] == "ceiling" for item in result["items"]))

    def test_empty_azure_and_deepl_providers_raise_without_network(self):
        with patch("urllib.request.urlopen") as open_url:
            with self.assertRaisesRegex(AzureTranslatorError, "Azure Translator Key") as azure:
                AzureTranslator("")
            with self.assertRaisesRegex(TranslationProviderError, "DeepL API Key") as deepl:
                DeepLProvider("")
            self.assertFalse(azure.exception.retryable)
            self.assertFalse(deepl.exception.retryable)
            open_url.assert_not_called()

class ConfigAndDirectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = str(Path(self.tmp.name) / ".tuyi_config.json")
        self.patch = patch("backend.config.CONFIG_PATH", self.path)
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.tmp.cleanup()

    def _assert_defaults(self, body):
        self.assertEqual(body["deepl_key"], "")
        self.assertEqual(body["azure_key"], "")
        self.assertEqual(body["openai_key"], "")
        self.assertEqual(body["openai_base"], "")
        self.assertEqual(body["provider"], "deepl")
        self.assertIsInstance(body["output_dir"], str)

    def test_corrupt_config_recovers_without_traceback(self):
        cases = ["{not json", "[]", "null", "\"nope\""]
        for raw in cases:
            Path(self.path).write_text(raw, encoding="utf-8")
            self._assert_defaults(load_config())
        self.assertTrue(list(Path(self.tmp.name).glob(".tuyi_config.json.corrupt-*")))

    def test_null_fields_and_unknown_provider_are_coerced(self):
        Path(self.path).write_text(
            json.dumps({"deepl_key": None, "provider": "nope", "openai_base": 123}),
            encoding="utf-8",
        )
        body = load_config()
        self.assertEqual(body["deepl_key"], "")
        self.assertEqual(body["provider"], "deepl")
        self.assertEqual(body["openai_base"], "123")

    def test_empty_table_both_directions_and_empty_engines(self):
        for mode, provider in (("zh_to_en", "deepl"), ("en_to_zh", "azure"), ("zh_to_en", "openai"), ("en_to_zh", "deepl")):
            payload = translate_rows([], mode=mode, provider=provider)
            self.assertEqual(payload["glossary"], 0)
            self.assertEqual(payload["mt"], 0)
            self.assertFalse(payload["has_engine"])
            self.assertEqual(payload["items"], [])


if __name__ == "__main__":
    unittest.main()
