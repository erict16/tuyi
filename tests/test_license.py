"""Licensing is gone: not on the default 图译 product path."""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class LicensePathTests(unittest.TestCase):
    def test_runtime_has_no_licensing_module(self):
        self.assertFalse((ROOT / "backend" / "licensing.py").exists())
        self.assertFalse((ROOT / "license_public_key.txt").exists())
        self.assertFalse((ROOT / "tools" / "license_issuer.py").exists())

    def test_quarantine_folder_is_gone(self):
        self.assertFalse((ROOT / "quarantine").exists())
        self.assertFalse((ROOT / "sketches").exists())
        self.assertFalse((ROOT / "docs" / "sketches").exists())
