"""The app icon people pick in 设置 > 外观和更新 (made by tools/make_icons.py).

Mac: the Dock icon while the app runs. Windows: the window, its taskbar button and the Start menu / desktop
shortcuts that open this copy. The pick is kept in ~/.tuyi_icon and shown again at every start.
"""

from __future__ import annotations

import glob
import os
import sys
import traceback
from pathlib import Path

ICONS = ("blueprint", "cream", "bold", "folder")
DEFAULT = ICONS[0]
ICON_FILE = Path.home() / ".tuyi_icon"


def picked() -> str:
    try:
        name = ICON_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return DEFAULT
    return name if name in ICONS else DEFAULT


def save(name: str) -> None:
    try:
        ICON_FILE.write_text(name, encoding="utf-8")
    except OSError:
        pass


def icon_file(name: str) -> Path | None:
    from backend.api import FRONTEND_DIST

    suffix = "-mac.png" if sys.platform == "darwin" else ".ico" if sys.platform == "win32" else ".png"
    path = Path(FRONTEND_DIST) / "app-icons" / f"{name}{suffix}"
    return path if path.is_file() else None


def _window_handle() -> int:
    import ctypes

    from backend.app_meta import APP_TITLE, APP_VERSION

    return ctypes.windll.user32.FindWindowW(None, f"{APP_TITLE} v{APP_VERSION}") or 0


def apply(name: str | None = None) -> dict:
    """Show the icon now. Unknown names fall back to the default."""
    name = name if name in ICONS else picked()
    path = icon_file(name)
    if path is None:
        return {"ok": False, "icon": name}
    try:
        if sys.platform == "darwin":
            _apply_mac(path)
        elif sys.platform == "win32":
            _apply_windows(name, path)
    except Exception:
        traceback.print_exc(file=sys.stderr)
        return {"ok": False, "icon": name}
    return {"ok": True, "icon": name}


def set_icon(name: str) -> dict:
    if name not in ICONS:
        return {"ok": False, "error": "没有这个图标"}
    save(name)
    return apply(name)


def _apply_mac(path: Path) -> None:
    from AppKit import NSApplication, NSImage
    from Foundation import NSOperationQueue, NSThread

    def paint():
        image = NSImage.alloc().initWithContentsOfFile_(str(path))
        if image is not None:
            NSApplication.sharedApplication().setApplicationIconImage_(image)

    if NSThread.isMainThread():
        paint()
    else:
        NSOperationQueue.mainQueue().addOperationWithBlock_(paint)


def _apply_windows(name: str, path: Path) -> None:
    import ctypes

    hwnd = _window_handle()
    if hwnd:
        u32 = ctypes.windll.user32
        u32.LoadImageW.restype = ctypes.c_void_p
        u32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
        u32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
        for which, metric in ((1, 11), (0, 49)):  # ICON_BIG / SM_CXICON, ICON_SMALL / SM_CXSMICON
            size = u32.GetSystemMetrics(metric)
            handle = u32.LoadImageW(None, str(path), 1, size, size, 0x0010)  # IMAGE_ICON, LR_LOADFROMFILE
            if handle:
                u32.SendMessageW(hwnd, 0x0080, which, handle)  # WM_SETICON
    # The taskbar shows the Start menu shortcut's icon, not the window's: the shortcuts that open this copy
    # take the picked icon too ("" = the exe's own icon, as Setup made them).
    if getattr(sys, "frozen", False):
        shortcut_icons("" if name == DEFAULT else str(path))


def _guid(text: str):
    import ctypes
    import uuid

    return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(text).bytes_le)


def _com(obj, index, argtypes, *args):
    import ctypes

    table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[index])(obj, *args)


def _shortcut_folders() -> list[str]:
    import ctypes

    appdata = os.environ.get("APPDATA") or ""
    buf = ctypes.create_unicode_buffer(1024)
    desktop = buf.value if ctypes.windll.shell32.SHGetFolderPathW(None, 0x0010, None, 0, buf) == 0 else ""
    return [
        p
        for p in (
            os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs"),
            desktop,
            os.path.join(appdata, "Microsoft", "Internet Explorer", "Quick Launch", "User Pinned", "TaskBar"),
        )
        if p and os.path.isdir(p)
    ]


def shortcut_icons(icon: str, exe: str | None = None, folders: list[str] | None = None) -> list[str]:
    """Give the shortcuts that open exe the icon `icon`; only the icon changes. Returns the changed shortcuts."""
    import ctypes
    from ctypes import wintypes

    def same(p):
        return os.path.normcase(os.path.realpath(p))

    exe = same(exe or sys.executable)
    ole32 = ctypes.windll.ole32
    ole32.CoInitialize(None)
    void, wstr = ctypes.c_void_p, ctypes.c_wchar_p
    changed = []
    for folder in _shortcut_folders() if folders is None else folders:
        for lnk in sorted(glob.glob(os.path.join(folder, "**", "*.lnk"), recursive=True)):
            link, store = void(), void()
            if ole32.CoCreateInstance(
                _guid("{00021401-0000-0000-C000-000000000046}"), None, 1,
                _guid("{000214F9-0000-0000-C000-000000000046}"), ctypes.byref(link),
            ) < 0:
                return changed
            try:
                buf, idx = ctypes.create_unicode_buffer(1024), ctypes.c_int()
                if (
                    _com(link, 0, [void, void], _guid("{0000010B-0000-0000-C000-000000000046}"), ctypes.byref(store)) < 0
                    or _com(store, 5, [wstr, wintypes.DWORD], lnk, 2) < 0
                    or _com(link, 3, [wstr, ctypes.c_int, void, wintypes.DWORD], buf, 1024, None, 0) != 0
                    or same(buf.value) != exe
                    or _com(link, 16, [wstr, ctypes.c_int, void], buf, 1024, ctypes.byref(idx)) < 0
                    or os.path.normcase(buf.value) == os.path.normcase(icon)
                ):
                    continue
                if _com(link, 17, [wstr, ctypes.c_int], icon, 0) >= 0 and _com(store, 6, [wstr, wintypes.BOOL], None, True) >= 0:
                    ctypes.windll.shell32.SHChangeNotify(0x00002000, 0x0005, wstr(lnk), None)
                    changed.append(lnk)
            finally:
                for obj in (store, link):
                    if obj.value:
                        _com(obj, 2, [])
    return changed
