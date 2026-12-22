import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.check_output([sys.executable, "-X", "utf8", *args], cwd=ROOT, encoding="utf8")


class DeploymentTests(unittest.TestCase):
    def test_skill(self):
        skill = run("-m", "tuyi", "skill", "show")
        self.assertTrue(skill.startswith("---\nname: tuyi\ndescription:"))
        for command in ("doctor", "extract", "apply", "verify", "pdf", "translate"):
            self.assertIn("tuyi " + command, skill)
        with tempfile.TemporaryDirectory() as tmp:
            run("-m", "tuyi", "skill", "install", "--target", tmp)
            self.assertEqual((Path(tmp) / "tuyi/SKILL.md").read_text("utf8"), skill)

    def test_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "kit"
            result = json.loads(run("scripts/pack_offline.py", "--dry-run", "-o", str(dest)))
            self.assertFalse(dest.exists())
            self.assertIn("download", result["commands"][1])
            self.assertIn("wheel", result["commands"][0])
            for f in ("install_offline.sh", "install_offline.ps1", "wheels/", "README.md"):
                self.assertIn(f, result["files"])

    def test_container_defaults(self):
        for file in ("Dockerfile", "docker-compose.yml"):
            text = (ROOT / file).read_text("utf8")
            for value in ("TUYI_OFFLINE=1", "/data/glossaries", "8765"):
                self.assertIn(value, text)
