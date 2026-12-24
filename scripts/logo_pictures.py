"""Draw the logo's own pictures (jcc/logo/<size>.png):  python scripts/logo_pictures.py

The scene is scripts/logo_scene.html: a ball made of layers of light, over the ring that projects it. It is photographed
once for large sizes and once closer, with fewer layers, for small ones; the smallest are drawn here on whole pixels. Needs
Pillow. Afterwards run scripts/brand.py, which makes every file from these.
"""
from __future__ import annotations

import base64
import io
import sys
import tempfile
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT, FULL = ROOT / "jcc" / "logo", 1024


def scene(*wanted: str) -> list:
    from PIL import Image
    from jcc import webview
    view, made = webview.WebView(types.SimpleNamespace(state_dir=Path(tempfile.mkdtemp(prefix="jcc-logo-"))),
                                 types.SimpleNamespace(load=lambda: {}, save=lambda _: None)), []
    try:
        view.start()
        view.call("Emulation.setDeviceMetricsOverride", {"width": FULL, "height": FULL, "deviceScaleFactor": 1, "mobile": False})
        for how in wanted:
            view.call("Page.navigate", {"url": (ROOT / "scripts" / "logo_scene.html").as_uri() + "?" + how})
            time.sleep(4)
            made.append(Image.open(io.BytesIO(base64.b64decode(view.call("Page.captureScreenshot", {"format": "png"})["data"]))).convert("RGB"))
    finally:
        view.stop()
    return made


# The smallest, in their own pixels: the ball's middle and radius, its layers from row to row, the ring's middle row, half its
# width and height, and how thick it is.
TINY = {16: ((8, 6, 5), ((1, 4), (5, 8), (9, 11)), (12, 7, 3), 1.0),
        20: ((10, 7.5, 6.5), ((1, 5), (6, 9), (10, 14)), (14.5, 9, 3.5), 1.1),
        24: ((12, 9, 8), ((1, 6), (8, 12), (14, 17)), (17.5, 10.5, 4.5), 1.4)}


def tiny(size: int):
    """Level and on whole pixels, so that the layers stay apart."""
    from PIL import Image, ImageDraw, ImageFilter
    more, ((cx, cy, r), layers, (ry, wide, high), line) = 16, TINY[size]
    big = size * more
    picture = Image.new("RGB", (big, big), (14, 16, 22))

    def oval(x, y, w, h):
        shape = Image.new("L", (big, big))
        ImageDraw.Draw(shape).ellipse(((x - w) * more, (y - h) * more, (x + w) * more - 1, (y + h) * more - 1), fill=255)
        return shape
    ring = oval(cx, ry, wide, high)
    ring.paste(0, mask=oval(cx, ry, wide - line * 1.25, high - line))
    ring.paste(0, mask=oval(cx, cy, r + size * 0.05, r + size * 0.05))
    picture.paste((40, 100, 245), mask=ring.filter(ImageFilter.GaussianBlur(big * 0.05)).point(lambda v: round(v * 0.8)))
    picture.paste((214, 230, 255), mask=ring)
    ball = oval(cx, cy, r, r)
    for n, (top, foot) in enumerate(layers):
        shade = Image.new("RGB", (1, big))
        for y in range(big):
            at = min(1.0, max(0.0, (y / more - top) / (foot - top)))
            upper = ((150, 192, 255), (112, 164, 255), (88, 142, 255))[n]
            shade.putpixel((0, y), tuple(round(a + (b - a) * at) for a, b in zip(upper, (255, 255, 255))))
        layer = Image.new("L", (big, big))
        layer.paste(ball.crop((0, top * more, big, foot * more)), (0, top * more))
        picture.paste(shade.resize((big, big)), mask=layer)
    return picture.resize((size, size), Image.BOX)


def main() -> int:
    from PIL import Image
    far, near = scene("", "small")
    OUT.mkdir(exist_ok=True)
    for size in (16, 20, 24, 32, 40, 48, 64, 256, 824, 1024):
        picture = tiny(size) if size <= 24 else (near if size <= 64 else far).resize((size, size), Image.LANCZOS)
        picture.save(OUT / f"{size}.png", optimize=True)
    print("Drawn. Now run: python scripts/brand.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
