#!/usr/bin/env python3
"""Make every icon file from the artwork in assets/icons/:  python tools/make_icons.py  (--check: change nothing,
exit 1 when a file is out of date).

assets/icons/<name>.png is a 1024 squircle tile that fills the square edge to edge. The first name is the app's
own icon; the others are the ones people can pick in 设置 > 外观和更新.

- Windows (.ico): the tile edge to edge, like the apps around it on the taskbar. Every image in it is a plain
  32-bit bitmap: System.Drawing.Icon, which pywebview uses on Windows, refuses PNG-compressed ones.
- macOS (-mac.png and docs/icons/app.png for the .icns): Apple's grid, the tile at 100-924 on a 1024 canvas
  with a soft shadow under it, so it sits the same size as the other apps in the Dock.
- The page (app-icons/<name>.png), the README, the landing and the favicon: the tile made smaller.
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "assets" / "icons"
NAMES = ("blueprint", "cream", "bold", "folder")
DEFAULT = NAMES[0]
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
PAGE_DIR = "frontend/public/app-icons"


def tile(name: str) -> Image.Image:
    return Image.open(ART / f"{name}.png").convert("RGBA")


def smaller(im: Image.Image, n: int) -> Image.Image:
    out = im.convert("RGBa").resize((n, n), Image.LANCZOS).convert("RGBA")
    if n <= 48:
        alpha = out.getchannel("A")
        out = out.convert("RGB").filter(ImageFilter.UnsharpMask(radius=0.6, percent=60, threshold=0)).convert("RGBA")
        out.putalpha(alpha)
    return out


def mac(im: Image.Image, n: int = 1024) -> Image.Image:
    """Apple's grid: the tile at 100-924 on 1024, a soft shadow below it."""
    canvas = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    body = smaller(im, 824)
    shadow = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
    dark = Image.new("RGBA", body.size, (0, 0, 0, 90))
    dark.putalpha(body.getchannel("A").point(lambda v: v * 90 // 255))
    shadow.alpha_composite(dark, (100, 112))
    shadow = shadow.filter(ImageFilter.GaussianBlur(14))
    canvas.alpha_composite(shadow)
    canvas.alpha_composite(body, (100, 100))
    return canvas if n == 1024 else smaller(canvas, n)


def png(im: Image.Image) -> bytes:
    out = io.BytesIO()
    im.save(out, format="PNG", optimize=True)
    return out.getvalue()


def ico(im: Image.Image) -> bytes:
    images = [smaller(im, n) for n in ICO_SIZES]
    out = io.BytesIO()
    images[-1].save(out, format="ICO", sizes=[i.size for i in images], append_images=images[:-1], bitmap_format="bmp")
    return out.getvalue()


def files():
    for name in NAMES:
        art = tile(name)
        yield f"{PAGE_DIR}/{name}.png", png(smaller(art, 256))
        yield f"{PAGE_DIR}/{name}-mac.png", png(mac(art, 512))
        yield f"{PAGE_DIR}/{name}.ico", ico(art)
    art = tile(DEFAULT)
    windows = ico(art)
    yield "ico.ico", windows
    yield "docs/icons/icon.ico", windows
    yield "docs/icons/app.png", png(mac(art))
    yield "docs/icons/app-rounded.png", png(smaller(art, 512))
    yield "frontend/public/favicon.png", png(smaller(art, 256))
    yield "landing/shots/mark.png", png(smaller(art, 128))
    yield "landing/shots/apple-touch-icon.png", png(smaller(art, 180))
    for name in NAMES:
        yield f"landing/shots/icon-{name}.png", png(smaller(tile(name), 256))


def main(check: bool = False) -> int:
    stale = []
    for rel, data in files():
        path = ROOT / rel
        if path.is_file() and path.read_bytes() == data:
            continue
        stale.append(rel)
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print("wrote", rel)
    if check and stale:
        print("out of date (run python tools/make_icons.py):", ", ".join(stale))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(check="--check" in sys.argv))
