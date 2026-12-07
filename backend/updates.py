"""GitHub Releases update check and in-app update. No telemetry.

Learned from GlintMail. Windows, when Setup installed this copy: download the release's Setup.exe, check its
size and SHA-256, run it with /VERYSILENT /waitpid=<this app> /relaunch=1 and quit; Setup waits for the app to
end, installs over it and opens the new version. Mac, when the .app sits where this user can replace it: download
the release's DMG, check it, copy Tuyi.app out of it and check that too (bundle id, version, signature); a small
helper waits for the app to quit, swaps the new app in (the old one comes back if anything fails) and opens it.
Any other copy (an unzipped folder) still updates from the release zip. A broken download never runs.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform as py_platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

from backend.app_meta import APP_VERSION, GITHUB_OWNER, GITHUB_REPO, GITHUB_URL

RELEASES_API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"
APPCAST_URL = f"{GITHUB_URL}/releases/latest/download/appcast.xml"
LATEST_YML_URL = f"{GITHUB_URL}/releases/latest/download/latest.yml"
MAX_UPDATE_BYTES = 800 * 1024 * 1024
WINDOWS_ZIP = "Tuyi_v{version}_windows_x64.zip"
MAC_ZIP = "Tuyi_v{version}_macOS_{arch}.zip"
WINDOWS_SETUP = "Tuyi_v{version}_Setup.exe"
MAC_DMG = "Tuyi_v{version}_macOS_{arch}.dmg"
BUNDLE_ID = "com.erict16.tuyi"
# installer/Tuyi_Setup.iss AppId: never changes, Setup finds the installed copy by it
SETUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{B3F91C4A-2D7E-4A18-9C55-8E1D0A7B6F32}_is1"

_state_lock = threading.Lock()
_state = {
    "phase": "idle",
    "percent": 0.0,
    "message": "",
    "latest": "",
    "restarting": False,
}
_cancel = threading.Event()


class ApplyError(Exception):
    """User-facing apply failure. Message is Chinese, no traceback."""


class Cancelled(ApplyError):
    """User stopped the download."""


def _parse_version(value: str) -> tuple[int, ...]:
    parts = []
    for chunk in (value or "").lstrip("v").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or (0,))


def is_newer(latest: str, current: str) -> bool:
    return _parse_version(latest) > _parse_version(current)


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) or getattr(sys, "_MEIPASS", None))


def current_platform() -> str:
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "other"


def current_arch() -> str:
    machine = (py_platform.machine() or "").lower()
    if machine in {"amd64", "x86_64"}:
        return "x86_64"
    if machine in {"arm64", "aarch64"}:
        return "arm64"
    return machine or "x86_64"


def install_dir() -> Path | None:
    if not is_frozen():
        return None
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        if exe.parent.name == "MacOS" and len(exe.parents) >= 2 and exe.parents[1].name == "Contents":
            return exe.parents[2]
        return exe.parent
    return exe.parent


def launch_path(dest: Path) -> Path:
    if dest.suffix.lower() == ".app" or dest.name.endswith(".app"):
        return dest
    return dest / "Tuyi.exe"


def setup_installed() -> Path | None:
    """The folder Setup installed this copy in (per user or for everyone), when it runs from there."""
    if not (is_frozen() and sys.platform == "win32"):
        return None
    here = install_dir()
    try:
        import winreg
    except ImportError:
        return None
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, SETUP_KEY) as key:
                where = winreg.QueryValueEx(key, "InstallLocation")[0]
        except OSError:
            continue
        if here and os.path.normcase(os.path.abspath(where)).rstrip("\\") == os.path.normcase(str(here)).rstrip("\\"):
            return Path(where)
    return None


def mac_app_place() -> Path | None:
    """The .app this Mac copy runs from, when it can be swapped for a new one: not on the disk image, not a copy
    macOS moved aside to open it (App Translocation), and in a folder this user may write."""
    if not (is_frozen() and sys.platform == "darwin"):
        return None
    app = install_dir()
    if app is None or not str(app).endswith(".app"):
        return None
    text = str(app)
    if text.startswith("/Volumes/") or "/AppTranslocation/" in text:
        return None
    app = Path(os.path.realpath(app))
    if os.access(app.parent, os.W_OK) and os.access(app, os.W_OK):
        return app
    return None


def install_method() -> str:
    """How this copy updates: setup (Windows Setup.exe), dmg (Mac), zip (an unzipped copy) or none."""
    plat = current_platform()
    if plat == "windows":
        return "setup" if setup_installed() else "zip"
    if plat == "macos":
        return "dmg" if mac_app_place() else "none"
    return "none"


def unavailable_payload(message: str) -> dict:
    return {
        "current": APP_VERSION,
        "latest": APP_VERSION,
        "available": False,
        "can_apply": False,
        "message": message,
        "html_url": f"{GITHUB_URL}/releases",
        "appcast_url": APPCAST_URL,
        "latest_yml_url": LATEST_YML_URL,
        "assets": [],
        "asset": None,
    }


def is_allowed_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url or "")
    if parsed.scheme != "https":
        return False
    host = (parsed.hostname or "").lower()
    path = parsed.path or ""
    if host in {"github.com", "www.github.com"}:
        return path.startswith(f"/{GITHUB_OWNER}/{GITHUB_REPO}/")
    return False


def asset_sha256(asset: dict) -> str:
    digest = str(asset.get("digest") or "")
    if digest.lower().startswith("sha256:"):
        return digest.split(":", 1)[1].strip().lower()
    return str(asset.get("sha256") or "").strip().lower()


def zip_name_for(version: str, plat: str, arch: str) -> str:
    if plat == "windows":
        return WINDOWS_ZIP.format(version=version)
    return MAC_ZIP.format(version=version, arch=arch)


def _is_platform_zip(name: str, plat: str, arch: str) -> bool:
    lower = (name or "").lower()
    if not lower.endswith(".zip"):
        return False
    if plat == "windows":
        return lower.endswith("_windows_x64.zip") and lower.startswith("tuyi_v")
    if plat == "macos":
        return lower.startswith("tuyi_v") and "_macos_" in lower and arch.lower() in lower
    return False


def pick_install_asset(assets: list[dict], plat: str, arch: str, version: str, method: str) -> dict | None:
    """The release file this copy updates from: the Setup.exe or the DMG when it can use them, else the zip."""
    if method == "setup" and plat == "windows":
        wanted = WINDOWS_SETUP.format(version=version).lower()
    elif method == "dmg" and plat == "macos":
        wanted = MAC_DMG.format(version=version, arch=arch).lower()
    else:
        return pick_update_asset(assets, plat, arch, version) if method == "zip" else None
    for item in assets or []:
        if str(item.get("name") or "").lower() == wanted and is_allowed_url(str(item.get("url") or "")):
            return item
    return pick_update_asset(assets, plat, arch, version) if plat == "windows" else None


def pick_update_asset(assets: list[dict], plat: str, arch: str, version: str) -> dict | None:
    if plat not in {"windows", "macos"}:
        return None
    wanted = zip_name_for(version, plat, arch).lower()
    named = []
    for item in assets or []:
        name = str(item.get("name") or "")
        url = str(item.get("url") or "")
        if not name or not url:
            continue
        if not is_allowed_url(url):
            continue
        named.append(item)
    for item in named:
        if str(item.get("name") or "").lower() == wanted:
            return item
    for item in named:
        if _is_platform_zip(str(item.get("name") or ""), plat, arch):
            return item
    return None


def check_github_release(timeout: float = 12.0) -> dict:
    """Return current vs latest. 403/404 are a calm payload, not a crash."""
    request = urllib.request.Request(
        RELEASES_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Tuyi/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return unavailable_payload("还没有 GitHub Release")
        if exc.code == 403:
            return unavailable_payload("GitHub API 暂不可用，打开 Releases 页查看")
        return unavailable_payload(f"检查更新失败（HTTP {exc.code}）")
    except (OSError, json.JSONDecodeError, ValueError, TypeError, UnicodeDecodeError, Exception):
        return unavailable_payload("GitHub API 暂不可用，打开 Releases 页查看")

    tag = str(payload.get("tag_name") or "").lstrip("v")
    assets = [
        {
            "name": item.get("name") or "",
            "url": item.get("browser_download_url") or "",
            "sha256": asset_sha256(item),
            "size": int(item.get("size") or 0),
        }
        for item in payload.get("assets") or []
        if item.get("browser_download_url")
    ]
    available = bool(tag) and is_newer(tag, APP_VERSION)
    plat = current_platform()
    method = install_method() if is_frozen() else "zip"
    asset = pick_install_asset(assets, plat, current_arch(), tag, method) if available else None
    can_apply = bool(available and asset and is_frozen() and plat in {"windows", "macos"})
    return {
        "current": APP_VERSION,
        "latest": tag or APP_VERSION,
        "available": available,
        "can_apply": can_apply,
        "message": "",
        "html_url": payload.get("html_url") or f"{GITHUB_URL}/releases",
        "notes": payload.get("body") or "",
        "assets": assets,
        "asset": asset,
        "appcast_url": APPCAST_URL,
        "latest_yml_url": LATEST_YML_URL,
    }


def update_status() -> dict:
    with _state_lock:
        return dict(_state)


def _set_state(**kwargs) -> None:
    with _state_lock:
        _state.update(kwargs)


def _cancelled() -> bool:
    return _cancel.is_set()


def request_cancel() -> dict:
    """Stop a download. Once files are being swapped, cancel is too late."""
    with _state_lock:
        phase = _state["phase"]
        if phase in {"applying", "restarting"}:
            return {"ok": False, "cancelled": False, "message": "已经在写文件，取消不了"}
        if phase in {"idle", "error"}:
            _cancel.set()
            return {"ok": True, "cancelled": True, "message": "已取消"}
        _cancel.set()
        _state.update(phase="cancelling", message="正在取消…")
    return {"ok": True, "cancelled": True, "message": "正在取消…"}


def _safe_extract(archive: Path, dest: Path) -> None:
    dest = dest.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or name.startswith("\\") or ".." in Path(name).parts:
                raise ApplyError("更新包路径不合法")
            target = (dest / name).resolve()
            if dest != target and not str(target).startswith(str(dest) + os.sep):
                raise ApplyError("更新包路径不合法")
        zf.extractall(dest)


def resolve_payload(extracted: Path) -> tuple[str, Path]:
    extracted = Path(extracted)
    windows_root = extracted / "Tuyi.exe"
    if windows_root.is_file() and (extracted / "_internal").is_dir():
        return "windows", extracted
    nested = extracted / "Tuyi"
    if (nested / "Tuyi.exe").is_file() and (nested / "_internal").is_dir():
        return "windows", nested
    app = extracted / "Tuyi.app"
    if (app / "Contents" / "MacOS" / "Tuyi").exists():
        return "macos", app
    if (extracted / "Contents" / "MacOS" / "Tuyi").exists():
        return "macos", extracted
    raise ApplyError("更新包内容不对")


def copy_payload(staging: Path, dest: Path) -> None:
    staging = Path(staging)
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    if staging.is_file():
        shutil.copy2(staging, dest / staging.name)
        return
    for item in staging.iterdir():
        target = dest / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True)
        else:
            shutil.copy2(item, target)


def windows_helper_text() -> str:
    return """param(
  [Parameter(Mandatory=$true)][int]$WaitPid,
  [Parameter(Mandatory=$true)][string]$Staging,
  [Parameter(Mandatory=$true)][string]$Dest,
  [Parameter(Mandatory=$true)][string]$Exe
)
while (Get-Process -Id $WaitPid -ErrorAction SilentlyContinue) {
  Start-Sleep -Milliseconds 400
}
Start-Sleep -Milliseconds 800
$robocopy = Join-Path $env:SystemRoot "System32\\robocopy.exe"
& $robocopy $Staging $Dest /E /IS /IT /R:3 /W:1 /NFL /NDL /NJH /NJS /NC /NS
if ($LASTEXITCODE -ge 8) { exit $LASTEXITCODE }
if (Test-Path -LiteralPath $Exe) {
  Start-Process -FilePath $Exe
}
"""


def macos_helper_text() -> str:
    return """#!/bin/bash
WaitPid="$1"
Staging="$2"
Dest="$3"
while kill -0 "$WaitPid" 2>/dev/null; do sleep 0.4; done
sleep 0.8
rm -rf "$Dest"
mkdir -p "$(dirname "$Dest")"
ditto "$Staging" "$Dest"
open "$Dest"
"""


def write_helper_script(directory: Path, plat: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    if plat == "windows":
        path = directory / "tuyi-apply.ps1"
        path.write_text(windows_helper_text(), encoding="utf-8")
        return path
    path = directory / "tuyi-apply.sh"
    path.write_text(macos_helper_text(), encoding="utf-8")
    path.chmod(path.stat().st_mode | 0o111)
    return path


def install_dir_writable(path: Path) -> bool:
    probe = Path(path) / ".tuyi-write-test"
    try:
        Path(path).mkdir(parents=True, exist_ok=True)
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def download_file(url: str, dest: Path, expected_sha: str = "", on_progress=None) -> str:
    if not is_allowed_url(url):
        raise ApplyError("更新地址无效")
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"Tuyi/{APP_VERSION}",
            "Accept": "application/octet-stream",
        },
    )
    hasher = hashlib.sha256()
    done = 0
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            total = int(response.headers.get("Content-Length") or 0)
            if total > MAX_UPDATE_BYTES:
                raise ApplyError("更新包太大")
            with dest.open("wb") as handle:
                while True:
                    if _cancelled():
                        raise Cancelled("已取消")
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    done += len(chunk)
                    if done > MAX_UPDATE_BYTES:
                        raise ApplyError("更新包太大")
                    handle.write(chunk)
                    hasher.update(chunk)
                    if total and on_progress:
                        on_progress(min(done / total, 1.0))
    except ApplyError:
        dest.unlink(missing_ok=True)
        raise
    except (OSError, urllib.error.URLError, ValueError, TypeError):
        dest.unlink(missing_ok=True)
        raise ApplyError("下载更新失败")
    digest = hasher.hexdigest().lower()
    if expected_sha and digest != expected_sha.lower():
        dest.unlink(missing_ok=True)
        raise ApplyError("更新包校验失败")
    if on_progress:
        on_progress(1.0)
    return digest


def spawn_helper(script: Path, args: list[str], plat: str, elevate: bool = False) -> None:
    if plat == "windows":
        powershell = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        ps_args = [
            "-NoProfile",
            "-WindowStyle",
            "Hidden",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            *args,
        ]
        if elevate:
            import ctypes

            params = subprocess.list2cmdline(ps_args)
            rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", powershell, params, None, 0)
            if rc <= 32:
                raise ApplyError("未获得管理员权限，无法写入安装目录")
            return
        flags = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
        subprocess.Popen(
            [powershell, *ps_args],
            close_fds=False,
            creationflags=flags,
        )
        return
    subprocess.Popen(
        ["bash", str(script), *args],
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def start_apply() -> dict:
    if not is_frozen():
        raise ApplyError("当前是源码运行，请安装后再使用应用内更新")
    if current_platform() not in {"windows", "macos"}:
        raise ApplyError("当前系统不支持应用内更新")
    dest = install_dir()
    if dest is None:
        raise ApplyError("找不到安装目录")
    with _state_lock:
        if _state["phase"] in {"checking", "downloading", "verifying", "applying"}:
            return {"ok": True, "started": True}
        _cancel.clear()
        _state.update(phase="checking", percent=0.0, message="正在检查…", latest="", restarting=False)
    thread = threading.Thread(target=_apply_worker, daemon=True)
    thread.start()
    return {"ok": True, "started": True}


def check_installer_file(path: Path) -> None:
    """The download is what its name says: a Windows program (MZ) or a disk image (its 512-byte koly trailer)."""
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as handle:
        if path.suffix.lower() == ".dmg":
            handle.seek(max(0, size - 512))
            if handle.read(4) != b"koly":
                raise ApplyError("更新包不是磁盘映像")
        elif handle.read(2) != b"MZ":
            raise ApplyError("更新包不是安装程序")


def run_setup(setup: Path, pid: int, elevate: bool = False) -> None:
    """Start Setup silently, apart from the app: it waits for this process to end (/waitpid), installs and opens
    the new version (/relaunch). A copy installed for everyone needs the admin prompt and /ALLUSERS."""
    args = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/waitpid={pid}", "/relaunch=1"]
    if elevate:
        import ctypes

        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", str(setup), subprocess.list2cmdline(args + ["/ALLUSERS"]), None, 0)
        if rc <= 32:
            raise ApplyError("没有拿到管理员权限，图译没有变")
        return
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [str(setup), *args],
        creationflags=flags,
        close_fds=True,
        env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"),
    )


def mac_stage(dmg: Path, version: str, folder: Path) -> Path:
    """Copy Tuyi.app out of the checked DMG into folder and check it: this app (bundle id), the version the
    release says and a signature that holds (ad-hoc still seals every file). Leaves nothing behind on a failure."""
    import plistlib

    folder = Path(folder)
    new = folder / "Tuyi.app"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    mount = Path(tempfile.mkdtemp(prefix="tuyi-update-mnt-"))
    try:
        try:
            subprocess.run(
                ["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-noverify", "-mountpoint", str(mount), str(dmg)],
                check=True, capture_output=True, timeout=120,
            )
        except (OSError, subprocess.SubprocessError):
            raise ApplyError("更新包打不开")
        try:
            src = mount / "Tuyi.app"
            if not src.is_dir():
                raise ApplyError("更新包里没有图译")
            try:
                subprocess.run(["ditto", str(src), str(new)], check=True, capture_output=True, timeout=300)
            except (OSError, subprocess.SubprocessError):
                raise ApplyError("新版本复制失败")
        finally:
            subprocess.run(["hdiutil", "detach", str(mount), "-force"], capture_output=True, timeout=60)
        try:
            with (new / "Contents" / "Info.plist").open("rb") as handle:
                info = plistlib.load(handle)
        except (OSError, ValueError):
            raise ApplyError("更新包内容不对")
        if info.get("CFBundleIdentifier") != BUNDLE_ID or info.get("CFBundleShortVersionString") != version:
            raise ApplyError("更新包版本不对")
        check = subprocess.run(["codesign", "--verify", "--deep", "--strict", str(new)], capture_output=True, timeout=180)
        if check.returncode != 0:
            raise ApplyError("更新包签名不对")
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(new)], capture_output=True, timeout=60)
        return new
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    finally:
        try:
            mount.rmdir()
        except OSError:
            pass


def mac_swap_text() -> str:
    """Waits for the app to quit, puts the new app where the old one was and opens it. The old app stays until
    the new one is in place; any step that fails puts it back and opens it."""
    return """#!/bin/sh
pid="$1"; new="$2"; app="$3"
echo "$(date) update: $new -> $app"
i=0
while kill -0 "$pid" 2>/dev/null; do
  i=$((i+1))
  if [ "$i" -gt 1800 ]; then echo "the app did not quit; nothing changed"; exit 1; fi
  sleep 0.1
done
old="$app.old-$$"
if mv "$app" "$old"; then
  if mv "$new" "$app" 2>/dev/null || ditto "$new" "$app"; then
    rm -rf "$old" "$(dirname "$new")"
    echo "updated"
  else
    echo "the new app could not be put in place; the old one goes back"
    rm -rf "$app"; mv "$old" "$app"
  fi
else
  echo "the old app could not be moved; nothing changed"
fi
open "$app"
"""


def run_mac_swap(new: Path, app: Path, work: Path) -> None:
    script = Path(work) / "tuyi-swap.sh"
    script.write_text(mac_swap_text(), encoding="utf-8")
    script.chmod(0o755)
    log = Path.home() / "Library" / "Logs" / "Tuyi.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as out:
        subprocess.Popen(
            ["/bin/sh", str(script), str(os.getpid()), str(new), str(app)],
            start_new_session=True, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
        )


def _apply_worker() -> None:
    archive = None
    try:
        info = check_github_release()
        if not info.get("available"):
            raise ApplyError(info.get("message") or "已是最新版本")
        asset = info.get("asset") or {}
        url = str(asset.get("url") or "")
        if not url:
            raise ApplyError("这个版本没有应用内更新包，请打开 Releases 下载安装包")
        plat = current_platform()
        dest = install_dir()
        if dest is None:
            raise ApplyError("找不到安装目录")
        name = str(asset.get("name") or "tuyi-update.zip")
        kind = "setup" if name.lower().endswith(".exe") else "dmg" if name.lower().endswith(".dmg") else "zip"
        sha = str(asset.get("sha256") or "")
        if kind != "zip" and not sha:
            raise ApplyError("这个版本没有校验值，请打开 Releases 下载安装包")
        latest = str(info.get("latest") or "")
        _set_state(phase="downloading", percent=0.0, message="正在下载更新…", latest=latest)
        work = Path(tempfile.mkdtemp(prefix="tuyi-update-"))
        archive = work / name
        download_file(
            url,
            archive,
            expected_sha=sha,
            on_progress=lambda value: _set_state(phase="downloading", percent=value, message="正在下载更新…"),
        )
        _set_state(phase="verifying", percent=1.0, message="正在校验…")
        if kind == "setup":
            check_installer_file(archive)
            _set_state(phase="applying", message="准备重启…")
            place = setup_installed() or dest
            run_setup(archive, os.getpid(), elevate=not install_dir_writable(place))
        elif kind == "dmg":
            check_installer_file(archive)
            app = mac_app_place()
            if app is None:
                raise ApplyError("图译不在可以替换的位置，请打开 Releases 下载安装包")
            new = mac_stage(archive, latest, work / "staged")
            archive.unlink(missing_ok=True)
            _set_state(phase="applying", message="准备重启…")
            run_mac_swap(new, app, work)
        else:
            extract_dir = work / "extracted"
            _safe_extract(archive, extract_dir)
            found, payload = resolve_payload(extract_dir)
            if found != plat:
                raise ApplyError("更新包和当前系统不匹配")
            helper = write_helper_script(work, plat)
            exe = launch_path(dest)
            _set_state(phase="applying", message="准备重启…")
            elevate = plat == "windows" and not install_dir_writable(dest)
            spawn_helper(
                helper,
                [str(os.getpid()), str(payload), str(dest), str(exe)],
                plat,
                elevate=elevate,
            )
        time.sleep(0.2)
        _set_state(phase="restarting", percent=1.0, message="正在重启…", restarting=True)
    except Cancelled:
        _set_state(phase="idle", percent=0.0, message="已取消", restarting=False)
        if archive:
            shutil.rmtree(archive.parent, ignore_errors=True)
    except ApplyError as exc:
        _set_state(phase="error", message=str(exc), restarting=False)
        if archive:
            shutil.rmtree(archive.parent, ignore_errors=True)
    except Exception:
        _set_state(phase="error", message="更新失败", restarting=False)
        if archive:
            shutil.rmtree(archive.parent, ignore_errors=True)
