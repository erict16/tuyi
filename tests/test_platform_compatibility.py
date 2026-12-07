"""Regression checks for the shared Windows/macOS desktop paths."""

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend import cad
from backend.api import system_accent_theme
from desktop.launcher import _webview_gui
from desktop.native_bridge import NativeBridge
from desktop import native_bridge as native_bridge_mod
from backend.api import TranslationService, service
from backend.app_meta import (
    DROPPED_FILES_DIR,
    LEGACY_DROPPED_FILES_DIR,
    migrate_legacy_dir,
    migrate_user_data,
)
from tests.frontend_source import ui_css, ui_source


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

    def test_windows_pack_is_tuyi_without_oda(self):
        root = Path(__file__).resolve().parents[1]
        spec = (root / "Tuyi.spec").read_text(encoding="utf-8")
        iss = (root / "installer" / "Tuyi_Setup.iss").read_text(encoding="utf-8")
        run_py = (root / "run.py").read_text(encoding="utf-8")
        self.assertIn('name="Tuyi"', spec)
        self.assertIn("console=False", spec)
        self.assertIn("backend.cli", spec)
        self.assertIn('name="tuyi-cli"', spec)
        self.assertIn("console=True", spec)
        self.assertEqual(spec.count("Analysis("), 1)
        self.assertIn("COLLECT", spec)
        self.assertIn("exclude_binaries=True", spec)
        self.assertIn("_internal", spec)
        self.assertNotIn("collect_submodules", spec)
        self.assertNotRegex(spec, r'(?m)^\s*datas \+= collect_data_files\("matplotlib"\)')
        self.assertIn("tuyi-cli.exe", run_py)
        self.assertIn("Tuyi.exe", iss)
        self.assertIn("tuyi-cli.exe", iss)
        self.assertIn("_internal", iss)
        self.assertIn("Tuyi_v{#MyAppVersion}_Setup", iss)
        self.assertIn('#define MyAppName "图译"', iss)
        self.assertNotIn("[UninstallDelete]", iss)
        self.assertNotIn("backend.licensing", spec)
        self.assertNotIn("ODAFileConverter", iss)
        self.assertNotIn("Honsen_CAD_Translator", spec)
        self.assertNotIn("Honsen_CAD_Translator", iss)

    def test_macos_pack_is_tuyi_without_oda(self):
        root = Path(__file__).resolve().parents[1]
        spec = (root / "Tuyi_macos.spec").read_text(encoding="utf-8")
        script = (root / "installer" / "build_macos.py").read_text(encoding="utf-8")
        self.assertIn('name="Tuyi.app"', spec)
        self.assertIn('name="Tuyi"', spec)
        self.assertIn('name="tuyi-cli"', spec)
        self.assertIn('bundle_identifier="com.erict16.tuyi"', spec)
        self.assertIn('"CFBundleDisplayName": "图译"', spec)
        self.assertIn('"LSBackgroundOnly": False', spec)
        self.assertIn('"LSUIElement": False', spec)
        self.assertIn('"NSPrincipalClass": "NSApplication"', spec)
        launcher = (root / "desktop" / "launcher.py").read_text(encoding="utf-8")
        self.assertIn("frameless=False", launcher)
        self.assertNotIn("frameless=not mac", launcher)
        self.assertIn('gui="cocoa"', launcher)
        self.assertIn("setActivationPolicy_", launcher)
        self.assertIn("/api/health", launcher)
        self.assertNotIn("server.started", launcher)
        self.assertIn("OPEN_EXTERNAL_LINKS_IN_BROWSER", launcher)
        ui = ui_source()
        css = ui_css()
        self.assertIn("isMacChrome", ui)
        self.assertIn("hasNativeTitlebar", ui)
        self.assertIn("data-native-titlebar", ui)
        self.assertNotIn("window.open(", ui)
        self.assertNotIn("window.open(data.html_url", ui)
        self.assertIn("cubic-bezier(0.23, 1, 0.32, 1)", css)
        self.assertIn("prefers-reduced-motion", css)
        self.assertIn("@starting-style", css)
        self.assertIn(".checking .spin", css)
        bridge = (root / "desktop" / "native_bridge.py").read_text(encoding="utf-8")
        self.assertNotIn("os._exit", bridge)
        self.assertIn("@app.get(\"/api/health\")", (root / "backend" / "api.py").read_text(encoding="utf-8"))
        self.assertIn("Library", launcher)
        self.assertIn("Tuyi.log", launcher)
        self.assertIn("fonts", spec)
        self.assertIn("backend.cli", spec)
        self.assertIn("backend.updates", spec)
        self.assertNotIn("backend.licensing", spec)
        self.assertNotIn("license_public_key.txt", spec)
        self.assertNotIn("Honsen", spec)
        self.assertNotIn("license_public_key", spec)
        self.assertIn("ODA is not packed", script)
        self.assertIn("ODA DMG must not be inside the app", script)
        self.assertIn('if "--oda-dmg" in sys.argv', script)
        self.assertNotIn('add_argument("--oda-dmg"', script)
        self.assertIn("--deep", script)
        self.assertIn("--keepParent", script)
        self.assertIn('symlink_to("/Applications")', script)
        self.assertIn("create_drag_install_dmg", script)
        self.assertIn("prepare_dmg_staging", script)
        self.assertIn("UDRW", script)
        self.assertIn("dmg-background.png", script)
        self.assertNotIn('-srcfolder", str(OUTPUT_APP)', " ".join(script.split()))

    def test_translate_button_writes_when_glossary_hits_and_some_rows_are_skipped(self):
        root = Path(__file__).resolve().parents[1]
        source = ui_source()
        start = source.index("async function translateFile")
        body = source[start:source.index("async function writeFile", start)]
        self.assertNotIn("if (data.skipped && !data.has_engine)", body)
        self.assertIn("return writeFile(path, next, summary)", body)
        self.assertIn("asText(row.target).trim()", body)

    def test_changelog_leads_with_app_version(self):
        import json

        from backend.app_meta import APP_VERSION

        root = Path(__file__).resolve().parents[1]
        data = json.loads((root / "changelog.json").read_text(encoding="utf-8"))
        self.assertEqual(data["changelog"][0]["version"], APP_VERSION)
        pkg = json.loads((root / "frontend" / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["version"], APP_VERSION)

    def test_pack_keeps_uvicorn_statreload(self):
        root = Path(__file__).resolve().parents[1]
        for name in ("Tuyi.spec", "Tuyi_macos.spec"):
            spec = (root / name).read_text(encoding="utf-8")
            start = spec.index("excludes = [")
            end = spec.index("]", start)
            excludes = spec[start:end]
            self.assertIn('"uvicorn.supervisors.statreload"', spec, name)
            self.assertNotIn("statreload", excludes, name)
            self.assertNotIn("watchfilesreload", excludes, name)

    def test_windows_ico_has_transparent_squircle_corners(self):
        import struct

        root = Path(__file__).resolve().parents[1]
        data = (root / "ico.ico").read_bytes()
        _reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual(kind, 1)
        self.assertGreaterEqual(count, 5)
        from PIL import Image

        with Image.open(root / "ico.ico") as raw:
            icon = raw.convert("RGBA")
        px = icon.load()
        w, h = icon.size
        self.assertEqual(px[0, 0][3], 0)
        self.assertEqual(px[w - 1, 0][3], 0)
        self.assertEqual(px[0, h - 1][3], 0)
        self.assertEqual(px[w - 1, h - 1][3], 0)

    def test_readme_icon_is_macos_squircle(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "icons" / "app-rounded.png"
        self.assertTrue(path.is_file())
        data = path.read_bytes()
        self.assertTrue(data.startswith(b"\x89PNG"))
        self.assertEqual(data[25], 6)  # IHDR color type RGBA
        readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertIn("docs/icons/app-rounded.png", readme)
        self.assertIn("<table>", readme)
        self.assertIn("<h3>术语管理</h3>", readme)
        self.assertIn("<h3>深色</h3>", readme)
        self.assertIn("<h1 align=\"center\">图译 Tuyi</h1>", readme)
        self.assertIn("DWG / DXF 图纸翻译软件", readme)
        self.assertIn("任何语言", readme)
        root = Path(__file__).resolve().parents[1]
        self.assertIn("DWG/DXF File Translator", (root / "README.en.md").read_text(encoding="utf-8"))
        for name in ("README.md", "README.en.md", "README.ja.md", "README.ko.md", "README.es.md"):
            text = (root / name).read_text(encoding="utf-8")
            self.assertTrue(text.split("<h1")[0].count('src="landing/shots/og.png"') == 1, name)
            for who in ("WorkBuddy", "ChatGPT", "Claude", "_Setup.exe", "macOS_arm64.dmg", "v0.1.15"):
                self.assertIn(who, text, f"{name}: {who}")
            # Apple silicon only since v0.1.13.
            self.assertNotIn("macOS_x86_64.dmg", text, name)
            self.assertNotIn("v0.1.12", text, name)
        self.assertIn("docs/screenshots/app-glossary.png", readme)
        self.assertIn("docs/screenshots/app-write.png", readme)
        self.assertIn("docs/screenshots/app-settings.png", readme)
        self.assertIn("docs/screenshots/app-home.png", readme)
        self.assertIn("docs/screenshots/app-dark.png", readme)
        self.assertNotIn("docs/screenshots/ui-", readme)
        from PIL import Image

        for name in ("app-home.png", "app-settings.png", "app-write.png", "app-glossary.png", "app-dark.png"):
            shot = Path(__file__).resolve().parents[1] / "docs" / "screenshots" / name
            px = Image.open(shot).convert("RGB").getpixel((0, 0))
            self.assertGreater(sum(px), 400, name)

    def test_release_workflows_use_app_version_and_tag_only(self):
        root = Path(__file__).resolve().parents[1]
        win = (root / ".github" / "workflows" / "windows-release.yml").read_text(encoding="utf-8")
        mac = (root / ".github" / "workflows" / "macos-release.yml").read_text(encoding="utf-8")
        self.assertIn("pack_version.py", win)
        self.assertIn("pack_version.py", mac)
        self.assertIn("if: github.ref_type == 'tag'", win)
        self.assertIn("if: github.ref_type == 'tag'", mac)
        self.assertNotIn("v0.1.2", win)
        self.assertNotIn("|| 'v0.1.2'", win)
        self.assertIn("macos-latest", mac)
        self.assertNotIn("macos-15-intel", mac)
        self.assertNotIn("x86_64", mac)
        self.assertNotIn("macos-13", mac)
        self.assertIn("build_macos.py", mac)
        self.assertIn("unittest discover", win)
        self.assertIn("unittest discover", mac)
        self.assertIn("windows_x64.zip", win)
        self.assertIn("pack_update_zip.py", win)
        self.assertIn("macOS_${{ matrix.arch }}.zip", mac)
        ci = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("unittest discover", ci)
        self.assertIn("npm run build", ci)
        self.assertIn("PYTHONUTF8", ci)
        bridge = (root / "desktop" / "native_bridge.py").read_text(encoding="utf-8")
        launch = (root / "desktop" / "launcher.py").read_text(encoding="utf-8")
        self.assertIn("set_chrome_theme", bridge)
        self.assertIn("NSAppearanceNameDarkAqua", bridge)
        self.assertIn("setBackgroundColor_", bridge)
        self.assertIn("1.0, 1.0, 1.0", bridge)
        self.assertIn("setTitlebarAppearsTransparent_(True)", bridge)
        self.assertIn('"#ffffff"', launch)
        self.assertIn("NSThread.isMainThread", bridge)
        self.assertIn("addOperationWithBlock_", bridge)
        self.assertIn("apply_chrome_theme", launch)
        self.assertIn("read_saved_dark", launch)
        self.assertIn("NSRequiresAquaSystemAppearance", (root / "Tuyi_macos.spec").read_text(encoding="utf-8"))
        ui = ui_source()
        self.assertIn("pywebviewready", ui)
        self.assertIn("windows-latest", ci)
        self.assertIn("macos-latest", ci)
        self.assertIn("requirements-macos.txt", ci)

    def test_landing_download_names_windows_and_mac_chips(self):
        root = Path(__file__).resolve().parents[1]
        html = (root / "landing" / "index.html").read_text(encoding="utf-8")
        en = (root / "landing" / "en.html").read_text(encoding="utf-8")
        script = (root / "landing" / "assets" / "site.js").read_text(encoding="utf-8")
        self.assertIn("Windows 10 / 11，64 位", html)
        self.assertIn("Apple 芯片", html)
        self.assertIn("Intel Mac 不支持", html)
        self.assertIn("关于本机", html)
        self.assertIn("仍要运行", html)
        self.assertIn("拖进「应用程序」", html)
        self.assertIn("跳到下载", html)
        self.assertIn("Run anyway", en)
        self.assertIn("About This Mac", en)
        for page in (html, en):
            self.assertIn("ODA File Converter", page)
            self.assertIn("DWG/DXF File Translator", page)
            self.assertIn("data-hero-dl", page)
            self.assertIn("data-stage", page)
            self.assertIn('src="assets/site.js"', page)
            self.assertIn('href="assets/site.css"', page)
            self.assertIn("shots/app-home.webp", page)
            self.assertIn('rel="icon" href="shots/mark.png"', page)
            self.assertIn('rel="apple-touch-icon" href="shots/apple-touch-icon.png"', page)
            for name in ("WorkBuddy", "ChatGPT", "Claude"):
                self.assertIn(name, page)
            for asset in ("Tuyi_v0.1.15_Setup.exe", "Tuyi_v0.1.15_windows_x64.zip", "Tuyi_v0.1.15_macOS_arm64.dmg"):
                self.assertIn(asset, page)
                self.assertIn(asset, script)
            self.assertNotIn("macOS_x86_64.dmg", page)
            self.assertNotIn("cdn.tailwindcss.com", page)
        for name in ("app-home.webp", "og.png"):
            self.assertTrue((root / "landing" / "shots" / name).is_file(), name)
        from PIL import Image

        for name in ("mark.png", "apple-touch-icon.png"):
            path = Path(__file__).resolve().parents[1] / "landing" / "shots" / name
            with Image.open(path) as raw:
                icon = raw.convert("RGBA")
            px = icon.load()
            w, h = icon.size
            self.assertEqual(px[0, 0][3], 0, name)
            self.assertEqual(px[w - 1, 0][3], 0, name)
            self.assertEqual(px[0, h - 1][3], 0, name)
            self.assertEqual(px[w - 1, h - 1][3], 0, name)
        spa = (Path(__file__).resolve().parents[1] / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn('rel="icon"', spa)
        self.assertIn("favicon.png", spa)
        fav = Path(__file__).resolve().parents[1] / "frontend" / "public" / "favicon.png"
        with Image.open(fav) as raw:
            icon = raw.convert("RGBA")
        px = icon.load()
        w, h = icon.size
        self.assertEqual(px[0, 0][3], 0)
        self.assertEqual(px[w - 1, h - 1][3], 0)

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

    def test_frozen_cli_exe_dispatches_to_cli(self):
        import run

        with (
            patch.object(run.sys, "frozen", True, create=True),
            patch.object(run.sys, "argv", [r"C:\Program Files\Tuyi\tuyi-cli.exe", "translate", "a.dxf"]),
            patch("backend.cli.main", return_value=0) as cli_main,
        ):
            with self.assertRaises(SystemExit) as caught:
                run.main()
        self.assertEqual(caught.exception.code, 0)
        cli_main.assert_called_once()

    def test_unfrozen_run_is_not_cli(self):
        import run

        self.assertFalse(run._frozen_cli())

    def test_development_app_dir_is_repository_root(self):
        self.assertEqual(cad.get_app_dir(), Path(__file__).resolve().parents[1])

    def test_chrome_theme_persists_without_gui(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "theme"
            with patch.object(native_bridge_mod, "THEME_FILE", path), patch.object(native_bridge_mod.sys, "platform", "linux"):
                self.assertFalse(native_bridge_mod.read_saved_dark())
                self.assertTrue(native_bridge_mod.apply_chrome_theme(True)["ok"])
                self.assertEqual(path.read_text(encoding="utf-8"), "dark")
                self.assertTrue(native_bridge_mod.read_saved_dark())
                native_bridge_mod.apply_chrome_theme("light")
                self.assertFalse(native_bridge_mod.read_saved_dark())

    def test_cad_picker_is_dwg_dxf_and_multiple(self):
        root = Path(__file__).resolve().parents[1]
        bridge = (root / "desktop" / "native_bridge.py").read_text(encoding="utf-8")
        ui = ui_source()
        self.assertIn('file_types=("图纸 (*.dwg;*.dxf)",)', bridge)
        self.assertIn("multiple=True", bridge)
        self.assertIn('accept=".dwg,.dxf"', ui)
        self.assertIn("multiple hidden", ui)
        self.assertIn("onAdd={openDrawings}", ui)
        self.assertIn("添加图纸", ui)
        self.assertIn("className=\"plus\"", ui)
        self.assertIn("rail-go", ui)
        self.assertIn("导出 PDF", ui)
        self.assertIn("自己配接口", ui)
        self.assertNotIn(">这台电脑<", ui)
        self.assertNotIn("自己的接口", ui)

    def test_frontend_ui_uses_os_titlebar_not_mac_lights_on_windows(self):
        root = Path(__file__).resolve().parents[1]
        ui = ui_source()
        css = ui_css()
        launcher = (root / "desktop" / "launcher.py").read_text(encoding="utf-8")
        self.assertIn("frameless=False", launcher)
        self.assertIn("/Win/i.test(platform)", ui)
        self.assertIn("className=\"lights\"", ui)
        self.assertIn("pywebview-drag-region", ui)
        self.assertIn("hasNativeTitlebar", ui)
        self.assertIn('data-native-titlebar={nativeTitlebar ? "true" : "false"}', ui)
        self.assertIn('[data-native-titlebar="true"] .lights', css)
        self.assertIn("display: none !important", css)
        self.assertIn("data-theme={theme}", ui)
        self.assertIn("[data-theme=\"dark\"]", css)
        self.assertIn("浅色", ui)
        self.assertIn("深色", ui)
        self.assertIn('view === "glossary"', ui)
        self.assertIn("删掉选中的", ui)
        self.assertIn("术语管理", ui)
        self.assertIn("快速翻译", ui)
        self.assertIn("检测", ui)
        self.assertIn("lang-pop", ui)
        self.assertIn('onOdaHelp={() => toggleSettings("wr")}', ui)
        self.assertIn("live missing", ui)
        self.assertIn('if (view === "glossary")', ui)
        self.assertIn("leavePage();", ui)
        self.assertIn("lucide-react", ui)
        self.assertIn("越南语", ui)
        self.assertIn("disabled={code === targetLang}", ui)
        self.assertIn("disabled={code === sourceLang}", ui)
        self.assertIn(".foot.slim", css)
        self.assertIn("font-weight: 400", css)
        self.assertIn(".split::before", css)
        self.assertIn("border-top: 1px solid var(--border)", css)
        self.assertIn(".live.missing", css)
        self.assertNotIn("词汇库", ui)
        self.assertIn("高级翻译设置", ui)
        self.assertNotIn("少用的", ui)
        self.assertIn("冻住看不见的图层", ui)
        self.assertIn("className={`go${translating", ui)
        self.assertIn("正在译…", ui)
        self.assertIn('view === "update"', ui)
        self.assertIn("以后再说", ui)
        self.assertIn("取消这次", ui)
        self.assertIn("/api/updates/cancel", ui)
        self.assertIn("检查更新", ui)
        self.assertNotIn(">全部文字", ui)
        self.assertIn("set-nav", ui)
        self.assertIn("外观和更新", ui)
        self.assertIn("图上怎么写", ui)
        self.assertIn("调整左右宽度", ui)
        self.assertIn("writeFile(", ui)
        self.assertIn("/api/drawings/close", ui)
        self.assertIn("去掉", ui)
        self.assertIn("style: layout", ui)
        self.assertIn(".go.busy .spin", css)
        self.assertIn("prefers-reduced-motion", css)

    def test_windows_setup_lets_user_pick_folder(self):
        iss = (Path(__file__).resolve().parents[1] / "installer" / "Tuyi_Setup.iss").read_text(encoding="utf-8-sig")
        # GlintMail-style one-page Setup: the folder is changed from the first page (更改…), not a page of its own
        self.assertIn("UsePreviousAppDir=yes", iss)
        self.assertIn("PrivilegesRequired=lowest", iss)
        self.assertIn("BrowseForFolder", iss)
        self.assertIn("zh.Change=更改…", iss)
        # the in-app update: Setup waits for the app, installs silently and opens the new version
        self.assertIn("{param:waitpid|0}", iss)
        self.assertIn("{param:relaunch|0}", iss)
        self.assertIn("{{B3F91C4A-2D7E-4A18-9C55-8E1D0A7B6F32}", iss)
        self.assertIn("OutputBaseFilename=Tuyi_v{#MyAppVersion}_Setup", iss)
        from backend.updates import copy_payload, install_dir, launch_path, windows_helper_text
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "D_drive" / "Tuyi"
            staging = Path(tmp) / "stage"
            staging.mkdir()
            dest.mkdir(parents=True)
            (staging / "Tuyi.exe").write_bytes(b"new")
            copy_payload(staging, dest)
            self.assertTrue((dest / "Tuyi.exe").is_file())
            self.assertEqual(launch_path(dest).name, "Tuyi.exe")
        helper = windows_helper_text()
        self.assertIn("$Dest", helper)
        self.assertIn("robocopy", helper)
        self.assertIn("$Exe", helper)
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Tuyi.exe"
            exe.write_bytes(b"x")
            with patch("backend.updates.is_frozen", return_value=True), patch("backend.updates.sys.platform", "win32"), patch("backend.updates.sys.executable", str(exe)):
                folder = install_dir()
            self.assertEqual(folder, Path(tmp).resolve())

    def test_windows_keeps_edgechromium_and_exe_candidates(self):
        with patch("desktop.launcher.sys.platform", "win32"):
            self.assertEqual(_webview_gui(), "edgechromium")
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

    def test_macos_uses_native_webview_and_unix_oda_candidates(self):
        with patch("desktop.launcher.sys.platform", "darwin"):
            self.assertIsNone(_webview_gui())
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

    def test_reveal_file_uses_finder_on_macos(self):
        with tempfile.NamedTemporaryFile() as output, patch("desktop.native_bridge.sys.platform", "darwin"), patch("desktop.native_bridge.subprocess.Popen") as popen:
            self.assertEqual(NativeBridge().reveal_file(output.name), {"ok": True})
        popen.assert_called_once_with(["open", "-R", os.path.normpath(output.name)])

    def test_default_output_is_downloads_and_does_not_create_tuyi_output(self):
        with tempfile.TemporaryDirectory() as home, patch("backend.api.Path.home", return_value=Path(home)), patch("backend.app_meta.Path.home", return_value=Path(home)):
            self.assertEqual(TranslationService.default_output_dir(), str(Path(home) / "Downloads"))
            legacy = str(Path(home) / "Documents" / "Tuyi output")
            self.assertEqual(TranslationService.default_output_dir(), str(Path(home) / "Downloads"))
            from backend.app_meta import resolve_output_dir
            self.assertEqual(resolve_output_dir(""), str(Path(home) / "Downloads"))
            self.assertEqual(resolve_output_dir(legacy), str(Path(home) / "Downloads"))
            self.assertFalse((Path(home) / "Documents" / "Tuyi output").exists())

    def test_macos_system_theme_uses_control_accent_colour(self):
        color = SimpleNamespace(
            colorUsingColorSpace_=lambda _: color,
            redComponent=lambda: 0.1,
            greenComponent=lambda: 0.2,
            blueComponent=lambda: 0.3,
        )
        color_class = SimpleNamespace(controlAccentColor=lambda: color)
        color_space = SimpleNamespace(sRGBColorSpace=lambda: object())
        with patch("backend.api.sys.platform", "darwin"), patch.dict("sys.modules", {"AppKit": SimpleNamespace(NSColor=color_class, NSColorSpace=color_space)}):
            self.assertEqual(system_accent_theme(), {"color": [0.1, 0.2, 0.3]})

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

    def test_dropped_files_cache_is_tuyi_hidden_dir(self):
        self.assertEqual(DROPPED_FILES_DIR.name, ".tuyi_dropped_files")
        self.assertEqual(LEGACY_DROPPED_FILES_DIR.name, "cad_translator_dropped_files")
        self.assertEqual(Path(service.dropped_files_dir).name, ".tuyi_dropped_files")
        api_src = (Path(__file__).resolve().parents[1] / "backend" / "api.py").read_text(encoding="utf-8")
        self.assertNotIn("cad_translator_dropped_files", api_src)

    def test_migrate_legacy_dropped_files_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            old = home / "cad_translator_dropped_files"
            new = home / ".tuyi_dropped_files"
            (old / "abc").mkdir(parents=True)
            (old / "abc" / "plan.dxf").write_bytes(b"dxf")
            migrate_legacy_dir(old, new)
            self.assertTrue((new / "abc" / "plan.dxf").is_file())
            self.assertEqual((new / "abc" / "plan.dxf").read_bytes(), b"dxf")
            self.assertFalse(old.exists())

            leftover = home / "cad_translator_dropped_files"
            leftover.mkdir()
            (leftover / "stale.dxf").write_bytes(b"old")
            migrate_legacy_dir(leftover, new)
            self.assertFalse((new / "stale.dxf").exists())
            self.assertTrue((new / "abc" / "plan.dxf").is_file())
            self.assertTrue((leftover / "stale.dxf").is_file())

    def test_migrate_user_data_copies_legacy_paths_once(self):
        import backend.app_meta as meta

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            legacy_config = home / ".cad_translator_config.json"
            current_config = home / ".tuyi_config.json"
            legacy_queue = home / ".cad_translator_queue.json"
            current_queue = home / ".tuyi_queue.json"
            legacy_assets = home / ".cad_translator_language_assets.sqlite3"
            current_assets = home / ".tuyi_language_assets.sqlite3"
            legacy_dropped = home / "cad_translator_dropped_files"
            current_dropped = home / ".tuyi_dropped_files"
            legacy_config.write_text('{"provider":"azure"}', encoding="utf-8")
            legacy_queue.write_text("[]", encoding="utf-8")
            legacy_assets.write_bytes(b"sqlite")
            (legacy_dropped / "abc").mkdir(parents=True)
            (legacy_dropped / "abc" / "plan.dxf").write_bytes(b"dxf")
            with (
                patch.object(meta, "CONFIG_PATH", current_config),
                patch.object(meta, "QUEUE_PATH", current_queue),
                patch.object(meta, "ASSETS_PATH", current_assets),
                patch.object(meta, "DROPPED_FILES_DIR", current_dropped),
                patch.object(meta, "LEGACY_CONFIG_PATH", legacy_config),
                patch.object(meta, "LEGACY_QUEUE_PATH", legacy_queue),
                patch.object(meta, "LEGACY_ASSETS_PATH", legacy_assets),
                patch.object(meta, "LEGACY_DROPPED_FILES_DIR", legacy_dropped),
            ):
                migrate_user_data()
                self.assertEqual(current_config.read_text(encoding="utf-8"), '{"provider":"azure"}')
                self.assertEqual(current_queue.read_text(encoding="utf-8"), "[]")
                self.assertEqual(current_assets.read_bytes(), b"sqlite")
                self.assertTrue((current_dropped / "abc" / "plan.dxf").is_file())
                current_config.write_text('{"provider":"deepl"}', encoding="utf-8")
                legacy_config.write_text('{"provider":"ollama"}', encoding="utf-8")
                migrate_user_data()
            self.assertEqual(current_config.read_text(encoding="utf-8"), '{"provider":"deepl"}')
            written = {path.name for path in home.iterdir()}
            self.assertIn(".tuyi_config.json", written)
            self.assertIn(".tuyi_queue.json", written)
            self.assertIn(".tuyi_language_assets.sqlite3", written)
            self.assertIn(".tuyi_dropped_files", written)


if __name__ == "__main__":
    unittest.main()
