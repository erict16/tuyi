import io
import json
import tempfile
from contextlib import redirect_stdout
from backend.cli import main
import unittest
from pathlib import Path
from types import SimpleNamespace

import ezdxf

from backend.drawings import extract_bundle
from backend.verify import warnings_for


class ReferenceTests(unittest.TestCase):
    def test_cycle_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = [Path(tmp).resolve() / name for name in ("a.dxf", "b.dxf")]
            for path, ref, label in [(a, b, "铁心"), (b, a, "油箱")]:
                doc = ezdxf.new()
                doc.add_xref_def(filename="./" + ref.name, name="link")
                doc.add_xref_def(filename="absent.dwg", name="missing")
                doc.modelspace().add_text(label)
                doc.saveas(path)
            self.assertEqual(extract_bundle(a)["files"], [str(a)])
            bundle = extract_bundle(a, follow_xrefs=True)
            self.assertEqual(bundle["files"], [str(a), str(b)])
            self.assertEqual(len(bundle["xref_warnings"]), 2)
            self.assertEqual({row["source"] for row in bundle["items"]}, {"油箱", "铁心"})

    def test_follow_in_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("parent", "child"):
                doc = ezdxf.new()
                if name == "parent":
                    doc.add_xref_def(filename="child.dxf", name="child")
                doc.modelspace().add_text("油箱")
                doc.saveas(root / (name + ".dxf"))
            for command, opts in (("translate", ["--provider", "off"]), ("apply", ["--map", str(root / "terms.json")])):
                (root / "terms.json").write_text('{"油箱":"tank"}', "utf8")
                with redirect_stdout(io.StringIO()) as stdout:
                    status = main([command, str(root / "parent.dxf"), "--follow-xrefs", "--json",
                                   "--output-dir", str(root / command), "--font", "test.ttf", *opts])
                self.assertEqual(status, 0, stdout.getvalue())
                results = json.loads(stdout.getvalue())["results"]
                self.assertEqual(len(results), 2)
                for result in results:
                    written = ezdxf.readfile(result["path"])
                    self.assertEqual(written.styles.get("Standard").dxf.font, "test.ttf")
                    self.assertEqual(written.modelspace().query("TEXT").first.dxf.text, "tank")

    def test_proxy(self):
        entity = SimpleNamespace(dxftype=lambda: "ACAD_PROXY_ENTITY",
            dxf=SimpleNamespace(handle="AB", layer="0"),
            acdb_proxy_entity=[SimpleNamespace(value="变压器")],
            proxy_graphic="高压绕组".encode("utf-16-le") + b"\0\0")
        doc = SimpleNamespace(blocks=[], entitydb={"AB": entity})
        warnings, _ = warnings_for(doc, "a.dxf", "zh-Hans")
        self.assertTrue({"变压器", "高压绕组"} <= {w["text"] for w in warnings})
