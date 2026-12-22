"""Rewrite SHX / Big Font styles to a Unicode TTF so CJK is not ???."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

CJK_RE = __import__("re").compile(r"[\u3400-\u9fff\u3040-\u30ff\uac00-\ud7af]")

SHX_NAMES = {
    "txt",
    "simplex",
    "complex",
    "italic",
    "gothice",
    "gothici",
    "gothice",
    "gbcbig",
    "chineset",
    "bigfont",
    "extfont",
}

BUNDLED_FONT_CANDIDATES = (
    "NotoSansSC-Regular.otf",
    "NotoSansSC-Regular.ttf",
    "SourceHanSansSC-Regular.otf",
)


TTF_SUFFIXES = {".ttf", ".otf", ".ttc"}


def looks_like_shx(name: str) -> bool:
    n = (name or "").strip().lower()
    if not n:
        return False
    stem = Path(n).stem.lower()
    return n.endswith(".shx") or stem in SHX_NAMES


def looks_like_unicode_font(name: str) -> bool:
    n = (name or "").strip().lower()
    return Path(n).suffix.lower() in TTF_SUFFIXES


_ezdxf_registered = False


def bundled_font_path() -> Path | None:
    from backend.app_meta import resource_base

    fonts_dir = resource_base() / "fonts"
    for name in BUNDLED_FONT_CANDIDATES:
        path = fonts_dir / name
        if path.is_file():
            return path
    return None


def register_cjk_font() -> Path | None:
    """Make the bundled Noto SC face visible to ezdxf drawing (PDF)."""
    global _ezdxf_registered
    path = bundled_font_path()
    if path is None:
        return None
    if not _ezdxf_registered:
        import platform as py_platform
        from ezdxf.fonts import fonts as ez_fonts
        from ezdxf.fonts.font_manager import FONT_DIRECTORIES, LINUX_FONT_DIRS

        dirs = [str(path.parent), *FONT_DIRECTORIES.get(py_platform.system(), LINUX_FONT_DIRS)]
        ez_fonts.font_manager.build(dirs, support_dirs=True)
        ez_fonts.font_manager.add_synonyms({path.name: "txt.shx"})
        ez_fonts.font_manager.add_synonyms({path.name: "txt"})
        _ezdxf_registered = True
    return path


def _user_fonts_dir() -> Path | None:
    home = Path.home()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / "Microsoft" / "Windows" / "Fonts"
        return home / "AppData" / "Local" / "Microsoft" / "Windows" / "Fonts"
    if sys.platform == "darwin":
        return home / "Library" / "Fonts"
    return home / ".local" / "share" / "fonts"


def install_bundled_font() -> Path | None:
    source = bundled_font_path()
    if source is None:
        return None
    dest_dir = _user_fonts_dir()
    if dest_dir is None:
        return source
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / source.name
    if not dest.exists():
        try:
            shutil.copy2(source, dest)
        except OSError:
            return source
    return dest


def unicode_font_filename() -> str:
    installed = install_bundled_font()
    if installed is not None:
        return installed.name
    if sys.platform == "win32":
        return "msyh.ttc"
    if sys.platform == "darwin":
        return "Songti.ttc"
    return "NotoSansSC-Regular.otf"


def target_font(target_lang, font_override=""):
    if font_override and font_override.casefold() != "auto":
        return font_override
    if target_lang.lower().split("-")[0] in {"zh", "ja", "ko"}:
        return unicode_font_filename()
    from ezdxf.fonts import fonts
    for name in ("arial.ttf", "LiberationSans-Regular.ttf", "DejaVuSans.ttf"):
        if fonts.font_manager.has_font(name):
            return name
    return unicode_font_filename()


def rewrite_shx_styles(doc, log=None, *, target_lang="en", font_override="") -> int:
    """Point SHX / Big Font styles at a Unicode font. Returns how many styles changed."""
    register_cjk_font()
    font = target_font(target_lang, font_override)
    force = font_override and font_override.casefold() != "auto"
    changed = 0
    for style in doc.styles:
        current = getattr(style.dxf, "font", "") or ""
        big = getattr(style.dxf, "bigfont", "") or ""
        if not force and looks_like_unicode_font(current) and not looks_like_shx(big):
            continue
        if not force and not (looks_like_shx(current) or looks_like_shx(big) or not current.strip()):
            continue
        style.dxf.font = font
        if hasattr(style.dxf, "bigfont"):
            try:
                style.dxf.bigfont = ""
            except Exception:
                pass
        changed += 1
        if log:
            log(f"STYLE {getattr(style.dxf, 'name', '?')}: {current or 'SHX'} → {font}")
    return changed


def ensure_cjk_style(doc, entity, text, *, plotting=False):
    """Keep the shared Latin style intact when a label still needs CJK."""
    chars = CJK_RE.findall(text)
    if not chars:
        return False
    name = "TUYI_CJK"
    current = entity.dxf.style
    if not plotting and current in doc.styles and current != name:
        from ezdxf.fonts import fonts
        face = doc.styles.get(current).dxf.font
        if face and fonts.font_manager.has_font(face):
            try:
                cmap = fonts.font_manager.get_ttf_font(face).getBestCmap()
                if cmap and all(ord(c) in cmap for c in chars):
                    return True
            except (KeyError, OSError, ValueError):
                pass
    if name not in doc.styles:
        doc.styles.add(name, font=unicode_font_filename())
    else:
        style = doc.styles.get(name)
        if style.dxf.font not in BUNDLED_FONT_CANDIDATES:
            style.dxf.font = unicode_font_filename()
        style.dxf.bigfont = ""
    entity.dxf.style = name
    return True
