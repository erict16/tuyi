"""Regression checks for shared Windows/macOS CAD paths."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import cad
from backend.app_meta import default_output_dir, migrate_user_data


class PlatformCompatibilityTests(unittest.TestCase):
    def test_docs_name_the_tuyi_cli(self):
        root = Path(__file__).resolve().parents[1]
        paths = [
            root / "AGENTS.md",
            root / "README.md",
            root / "README.en.md",
        ]
        for path in paths:
            text = path.read_text(encoding="utf-8")
            self.assertIn("python -m tuyi", text, path.name)

    def test_safe_log_survives_cp1252_stdout(self):
        from backend.translator import CADChineseTranslator

        class LatinStdout:
            encoding = "cp1252"

            def write(self, text):
                text.encode("cp1252")
                return len(text)

            def flush(self):
                return None

        translator = CADChineseTranslator(log_callback=None)
        with patch("backend.translator.sys.stdout", LatinStdout()):
            translator.safe_log("块参照 PANEL 中发现 1 个块内文字")

    def test_development_app_dir_is_repository_root(self):
        self.assertEqual(cad.get_app_dir(), Path(__file__).resolve().parents[1])

    def test_windows_exe_candidates(self):
        with (
            patch("backend.cad.sys.platform", "win32"),
            patch("backend.cad.shutil.which", return_value=None),
            patch.dict(os.environ, {}, clear=True),
        ):
            candidates = cad.odafc_candidate_paths()
        self.assertTrue(any(path.name == "ODAFileConverter.exe" for path in candidates))
        self.assertIn(Path(cad.ODA_SYSTEM_EXE), candidates)

    def test_windows_finds_oda_on_path(self):
        found = r"C:\Apps\ODAFileConverter\ODAFileConverter.exe"
        with (
            patch("backend.cad.sys.platform", "win32"),
            patch("backend.cad.shutil.which", return_value=found),
            patch.dict(os.environ, {}, clear=True),
        ):
            candidates = cad.odafc_candidate_paths()
        self.assertIn(Path(found), candidates)

    def test_macos_unix_oda_candidates(self):
        with (
            patch("backend.cad.sys.platform", "darwin"),
            patch("backend.cad.shutil.which", return_value=None),
            patch.dict(os.environ, {}, clear=True),
        ):
            candidates = cad.odafc_candidate_paths()
        expected_local_app = cad.get_app_dir() / "ODAFileConverter.app" / "Contents" / "MacOS" / "ODAFileConverter"
        self.assertIn(expected_local_app, candidates)
        self.assertTrue(any(path.as_posix().endswith(".app/Contents/MacOS/ODAFileConverter") for path in candidates))
        self.assertTrue(any(path.name == "ODAFileConverter" for path in candidates))

    def test_frozen_macos_app_finds_adjacent_oda_app(self):
        executable = "/tmp/cad-dist/Tuyi.app/Contents/MacOS/Tuyi"
        exe = Path(executable).resolve()
        app_root = next(parent for parent in exe.parents if parent.suffix == ".app")
        adjacent = (app_root.parent / "ODAFileConverter.app" / "Contents" / "MacOS" / "ODAFileConverter").resolve()
        helpers = (
            app_root / "Contents" / "Helpers" / "ODAFileConverter.app" / "Contents" / "MacOS" / "ODAFileConverter"
        ).resolve()
        with (
            patch("backend.cad.sys.platform", "darwin"),
            patch("backend.cad.sys.executable", executable),
            patch.object(cad.sys, "frozen", True, create=True),
            patch("backend.cad.shutil.which", return_value=None),
            patch.dict(os.environ, {}, clear=True),
        ):
            candidates = [path.resolve() for path in cad.odafc_candidate_paths()]
            self.assertIn(adjacent, candidates)
            self.assertIn(helpers, candidates)

    def test_embedded_oda_dmg_is_not_mounted(self):
        self.assertIsNone(cad._mount_embedded_macos_odafc())

    def test_default_output_is_downloads_and_does_not_create_tuyi_output(self):
        with tempfile.TemporaryDirectory() as home, patch("backend.app_meta.Path.home", return_value=Path(home)):
            self.assertEqual(default_output_dir(), str(Path(home) / "Downloads"))
            legacy = str(Path(home) / "Documents" / "Tuyi output")
            self.assertEqual(default_output_dir(), str(Path(home) / "Downloads"))
            from backend.app_meta import resolve_output_dir
            self.assertEqual(resolve_output_dir(""), str(Path(home) / "Downloads"))
            self.assertEqual(resolve_output_dir(legacy), str(Path(home) / "Downloads"))
            self.assertFalse((Path(home) / "Documents" / "Tuyi output").exists())

    def test_macos_oda_stages_unicode_filename_as_ascii(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "Plan Mât.dwg"
            destination = Path(root) / "output.dxf"
            source.write_bytes(b"dwg")
            def fake_open(command, **_):
                args_index = command.index("--args")
                output_dir = Path(command[args_index + 2])
                (output_dir / "input.dxf").write_bytes(b"dxf")
                return SimpleNamespace(returncode=0, stdout="", stderr="")

            with (
                patch("backend.cad.sys.platform", "darwin"),
                patch("backend.cad.resolve_odafc_path", return_value="/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter"),
                patch("backend.cad.subprocess.run", side_effect=fake_open) as run,
            ):
                cad.convert_with_odafc(str(source), str(destination), version="ACAD2010", replace=True)
            command = run.call_args.args[0]
            self.assertEqual(command[:6], ["open", "-g", "-j", "-W", "-n", "-a"])
            self.assertEqual(command[-1], "input.dwg")
            self.assertEqual(destination.read_bytes(), b"dxf")

    def test_same_dwg_launches_oda_once(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "plan.dwg"
            source.write_bytes(b"dwg v1")
            launches = []

            def fake_convert(src, dest, **_):
                launches.append(src)
                Path(dest).write_bytes(b"dxf of " + Path(src).read_bytes())

            with (
                patch("backend.app_meta.ODA_CACHE_DIR", Path(root) / "cache"),
                patch("backend.cad.require_odafc"),
                patch("backend.cad.convert_with_odafc", side_effect=fake_convert),
            ):
                for name in ("extract.dxf", "writeback.dxf"):
                    cad.dwg_to_work_dxf(str(source), str(Path(root) / name))
                self.assertEqual(len(launches), 1)
                self.assertEqual((Path(root) / "writeback.dxf").read_bytes(), b"dxf of dwg v1")

                source.write_bytes(b"dwg v2")
                cad.dwg_to_work_dxf(str(source), str(Path(root) / "edited.dxf"))
                self.assertEqual(len(launches), 2)
                self.assertEqual((Path(root) / "edited.dxf").read_bytes(), b"dxf of dwg v2")

    def test_oda_working_dxf_uses_an_oda_output_identifier(self):
        self.assertEqual(cad.WORK_DXF_VERSION, "ACAD2010")
        self.assertIn(cad.WORK_DXF_VERSION, cad.ODA_OUTPUT_VERSIONS)

    def test_migrate_user_data_copies_legacy_paths_once(self):
        import backend.app_meta as meta

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            legacy_config = home / ".cad_translator_config.json"
            current_config = home / ".tuyi_config.json"
            legacy_assets = home / ".cad_translator_language_assets.sqlite3"
            current_assets = home / ".tuyi_language_assets.sqlite3"
            legacy_config.write_text('{"provider":"azure"}', encoding="utf-8")
            legacy_assets.write_bytes(b"sqlite")
            with (
                patch.object(meta, "CONFIG_PATH", current_config),
                patch.object(meta, "ASSETS_PATH", current_assets),
                patch.object(meta, "LEGACY_CONFIG_PATH", legacy_config),
                patch.object(meta, "LEGACY_ASSETS_PATH", legacy_assets),
            ):
                migrate_user_data()
                self.assertEqual(current_config.read_text(encoding="utf-8"), '{"provider":"azure"}')
                self.assertEqual(current_assets.read_bytes(), b"sqlite")
                current_config.write_text('{"provider":"deepl"}', encoding="utf-8")
                legacy_config.write_text('{"provider":"ollama"}', encoding="utf-8")
                migrate_user_data()
            self.assertEqual(current_config.read_text(encoding="utf-8"), '{"provider":"deepl"}')
            written = {path.name for path in home.iterdir()}
            self.assertIn(".tuyi_config.json", written)
            self.assertIn(".tuyi_language_assets.sqlite3", written)


if __name__ == "__main__":
    unittest.main()
