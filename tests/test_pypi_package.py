"""The PyPI package (pyproject.toml): the tuyi command with what the CLI needs, nothing of the desktop app."""
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESKTOP_ONLY = {"fastapi", "python-multipart", "pywebview", "uvicorn", "cryptography"}


def names(lines):
    return {re.split(r"[<>=\[;\s]", line.strip(), maxsplit=1)[0].lower()
            for line in lines if line.strip() and not line.strip().startswith("#")}


class PypiPackageTests(unittest.TestCase):
    def setUp(self):
        self.meta = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    def test_command_and_version(self):
        project = self.meta["project"]
        self.assertEqual(project["name"], "tuyi")
        self.assertEqual(project["scripts"], {"tuyi": "tuyi:main"})
        self.assertEqual(self.meta["tool"]["setuptools"]["dynamic"]["version"]["attr"],
                         "tuyi.backend.app_meta.APP_VERSION")

    def test_backend_font_and_glossaries_go_in_the_package(self):
        dirs = self.meta["tool"]["setuptools"]["package-dir"]
        self.assertEqual(dirs["tuyi.backend"], "backend")
        self.assertEqual(dirs["tuyi.fonts"], "fonts")
        self.assertEqual(dirs["tuyi.glossaries"], "glossaries")
        packaged = set(self.meta["tool"]["setuptools"]["packages"])
        for sub in (ROOT / "backend").iterdir():
            if sub.is_dir() and (sub / "__init__.py").exists():
                self.assertIn("tuyi.backend." + sub.name, packaged)

    def test_dependencies_are_the_app_ones_without_the_desktop(self):
        wanted = names((ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines())
        self.assertFalse(wanted & DESKTOP_ONLY)
        self.assertEqual(names(self.meta["project"]["dependencies"]), wanted)


if __name__ == "__main__":
    unittest.main()
