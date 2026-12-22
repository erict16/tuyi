import io
import json
import tempfile
import threading
import unittest
import zipfile
from http.client import HTTPConnection
from pathlib import Path

import ezdxf
from openpyxl import load_workbook

from backend.server import TuyiHTTPServer

CAD = (Path(__file__).parent / "fixtures/floor_plan.dxf").read_bytes()


class IntranetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        (Path(tmp.name) / "plant.json").write_text('{"abc":"def"}')
        cls.server = TuyiHTTPServer(("127.0.0.1", 0), offline=True, glossary_dir=tmp.name,
                                   api_token="secret", provider="off", max_upload_mb=2)
        cls.addClassCleanup(cls.server.server_close)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, body=None, status=200, auth="Bearer secret", **headers):
        conn = HTTPConnection(*self.server.server_address, timeout=90)
        try:
            if auth:
                headers["Authorization"] = auth
            conn.request("GET" if body is None else "POST", path, body, headers)
            r = conn.getresponse()
            data = r.read()
            self.assertEqual(r.status, status, data[:400])
            return data
        finally:
            conn.close()

    def post(self, action, name="plan.dxf", data=CAD, mapping=None, status=200, **opts):
        parts = [('file"; filename="' + name, data)]
        if mapping:
            parts.append(('map"; filename="terms.json', mapping))
        parts.extend((k, v.encode()) for k, v in opts.items())
        body = b"".join(b'--demo\r\nContent-Disposition: form-data; name="' + key.encode()
                        + b'"\r\n\r\n' + value + b'\r\n' for key, value in parts)
        return self.request("/api/v1/" + action, body + b"--demo--\r\n", status,
                            **{"Content-Type": "multipart/form-data; boundary=demo"})

    def test_portal_and_auth(self):
        html = self.request("/", auth=None).decode()
        self.assertIn("<html", html)
        self.assertNotRegex(html, r"https?://|<link|<script\s+src")
        health = json.loads(self.request("/api/v1/health", auth=None))
        self.assertTrue(health["offline"] and health["auth_required"])
        self.assertIn("transformer", health["glossaries"])
        self.request("/api/v1/glossaries", status=401, auth=None)
        self.request("/api/v1/extract", b"", status=401, auth="Bearer wrong")
        packs = json.loads(self.request("/api/v1/glossaries", auth=None, **{"X-API-Key": "secret"}))
        self.assertIn({"name": "plant.json", "count": 1}, packs)
        self.request("/api/v1/glossaries")

    def test_extract(self):
        result = json.loads(self.post("extract", bundle="1"))
        self.assertTrue(result["items"][0]["target"])
        self.assertIn(b"floor plan", self.post("extract", format="csv"))
        book = load_workbook(io.BytesIO(self.post("extract", format="xlsx")))
        self.assertGreater(book.active.max_row, 1)
        book.close()

    def check_text(self, data, expected):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "result.dxf"
            path.write_bytes(data)
            self.assertIn(expected, [e.dxf.text for e in ezdxf.readfile(path).modelspace().query("TEXT")])

    def test_apply(self):
        mapping = json.dumps({"平面布置图": "Site"}).encode()
        self.check_text(self.post("apply", mapping=mapping), "Site")

    def test_translate_offline(self):
        for provider in ("deepl", "azure"):
            self.post("translate", provider=provider, status=400)
        self.check_text(self.post("translate", provider="off"), "floor plan")
        with zipfile.ZipFile(io.BytesIO(self.post("translate", with_pdf="1"))) as z:
            self.assertIn("layout_collisions", json.loads(z.read("verify.json"))[0])
            self.assertTrue(any(n.endswith(".dxf") for n in z.namelist()))
            self.assertTrue(z.read(next(n for n in z.namelist() if n.endswith(".pdf"))).startswith(b"%PDF"))

    def test_verify_and_pdf(self):
        self.assertTrue(json.loads(self.post("verify", source_lang="zh-Hans"))["leftover_source"])
        self.assertTrue(self.post("pdf", appearance="黑白", paper="a4").startswith(b"%PDF"))

    def test_archive_and_limits(self):
        self.post("extract", glossary="../secret.json", status=400)
        self.request("/api/v1/apply", b"", status=413, **{"Content-Length": "3000000"})
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("../../a.dxf", CAD)
            z.writestr("dir/b.dxf", CAD)
        result = self.post("translate", "batch.zip", stream.getvalue())
        with zipfile.ZipFile(io.BytesIO(result)) as z:
            self.assertEqual(len(z.namelist()), 3)
            self.assertFalse(any("/" in n for n in z.namelist()))
        with zipfile.ZipFile(stream, "a", zipfile.ZIP_DEFLATED) as z:
            z.writestr("huge.dxf", bytes(3000000))
        self.post("extract", "large.zip", stream.getvalue(), status=413)
