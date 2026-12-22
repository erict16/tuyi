import json
import subprocess
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

import ezdxf

from backend.server import TuyiHTTPServer


def rpc(method, **params):
    return dict(jsonrpc="2.0", id=1, method=method, params=params)


def call(name, **args):
    return rpc("tools/call", name="tuyi_" + name, arguments=args)


INIT = dict(jsonrpc="2.0", method="notifications/initialized")
CMD = [sys.executable, "-m", "tuyi", "mcp"]


class MCPTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.inputs = [str(self.root / "in.dxf")]
        doc = ezdxf.new()
        doc.modelspace().add_text("变压器")
        doc.saveas(self.inputs[0])

    def test_config(self):
        config = json.loads(subprocess.check_output(CMD + ["--print-config"]))
        self.assertEqual(config, {"mcpServers": {"tuyi": {"command": "tuyi", "args": ["mcp"]}}})

    def test_stdio(self):
        out = str(self.root / "review.dxf")
        (self.root / "plant.json").write_text('{"abc":"def"}')
        messages = [
            rpc("initialize", protocolVersion="2024-11-05"), INIT, rpc("ping"),
            rpc("tools/list"), rpc("resources/list"), rpc("resources/read", uri="tuyi://skill"),
            rpc("resources/read", uri="tuyi://glossaries"), call("doctor"),
            call("extract", inputs=self.inputs),
            call("apply", inputs=self.inputs, translations={"变压器": "Transformer"}, output=out),
            call("verify", inputs=[out]),
            call("pdf", inputs=[out], output_dir=str(self.root), png=True, dpi=72),
            call("translate", inputs=self.inputs, provider="off", output_dir=str(self.root)),
            call("apply", inputs=self.inputs, translations={"items": [dict(source="变压器", target="TX")]},
                 output=str(self.root / "bundle.dxf")),
            call("translate", inputs=self.inputs, provider="deepl", offline=False)]
        data = "".join(json.dumps(m) + "\n" for m in messages)
        proc = subprocess.run(CMD + ["--offline", "--glossary-dir", str(self.root)], input=data,
                              capture_output=True, encoding="utf8", check=True, timeout=90)
        responses = [json.loads(line)["result"] for line in proc.stdout.splitlines()]
        self.assertEqual(len(responses), len(messages)-1)
        init, ping, tools, resources, skill, packs, *results = responses
        self.assertEqual(init["protocolVersion"], "2024-11-05")
        self.assertEqual(ping, {})
        self.assertEqual(len(tools["tools"]), 6)
        self.assertEqual(len(resources["resources"]), 2)
        self.assertIn("tuyi extract", skill["contents"][0]["text"])
        self.assertIn("plant.json", packs["contents"][0]["text"])
        for result in results[:-1]:
            self.assertFalse(result["isError"], result["structuredContent"])
            self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])
        self.assertTrue(results[0]["structuredContent"]["offline"])
        self.assertEqual(results[1]["structuredContent"]["items"][0]["source"], "变压器")
        self.assertEqual(next(iter(ezdxf.readfile(out).modelspace())).dxf.text, "Transformer")
        self.assertTrue(Path(results[4]["structuredContent"]["png"][0]).is_file())
        self.assertTrue(results[-1]["isError"])
        self.assertIn("Offline", results[-1]["structuredContent"]["error"])

    def test_http(self):
        server = TuyiHTTPServer(("127.0.0.1", 0), offline=True, api_token="secret")
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)

        def post(msg, status=200, auth=True):
            conn = HTTPConnection(*server.server_address, timeout=30)
            self.addCleanup(conn.close)
            headers = {"Content-Type": "application/json"}
            if auth:
                headers["Authorization"] = "Bearer secret"
            conn.request("POST", "/mcp", json.dumps(msg), headers)
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            return response.read()

        post(rpc("ping"), 401, False)
        self.assertEqual(json.loads(post(rpc("initialize")))["result"]["protocolVersion"], "2025-03-26")
        self.assertEqual(post(INIT, 202), b"")
        result = json.loads(post(call("translate", inputs=self.inputs, provider="deepl", offline=False)))["result"]
        self.assertTrue(result["isError"])
        self.assertIn("Offline", result["structuredContent"]["error"])
