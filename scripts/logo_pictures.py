"""Draw the logo's own pictures (jcc/logo/<size>.png):  python scripts/logo_pictures.py

The scene is scripts/logo_scene.html: the J of JARVIS's lettering on the rings of light. It is photographed once for large
sizes and once closer for small ones; the smallest are drawn here, straight on and on whole pixels, to stay clear. Needs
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


def tiny(size: int):
    """Straight on: the J on whole pixels, over one ring of light."""
    from PIL import Image, ImageDraw, ImageFilter
    more = 16
    big, line = size * more, max(3, round(size * 0.19))
    ground = Image.new("RGB", (1, big))
    for y in range(big):
        ground.putpixel((0, y), tuple(round(a + (b - a) * y / big) for a, b in zip((40, 52, 92), (12, 16, 34))))
    picture = ground.resize((big, big))
    left, right, top, foot = round(size * 0.25), round(size * 0.25) + 2 * line + max(2, round(size * 0.13)), max(1, round(size * 0.1)), round(size * 0.82)
    ring = Image.new("L", (big, big))
    ImageDraw.Draw(ring).ellipse((-0.02 * big, 0.66 * big, 1.02 * big, 0.99 * big), outline=255, width=round(big * 0.05))
    glow = ring.filter(ImageFilter.GaussianBlur(big * 0.05))
    picture.paste((90, 130, 245), mask=glow)
    picture.paste((143, 176, 255), mask=ring)
    mark, wide = Image.new("L", (big, big)), (right - left) * more
    pen = ImageDraw.Draw(mark)
    bowl = foot * more - wide // 2                                      # the middle of the bowl
    box = (left * more, bowl - wide // 2, right * more - 1, bowl + wide // 2 - 1)
    pen.pieslice(box, 0, 180, fill=255)
    pen.ellipse((box[0] + line * more, box[1] + line * more, box[2] - line * more, box[3] - line * more), fill=0)
    pen.rectangle(((right - line) * more, top * more, right * more - 1, bowl), fill=255)
    pen.rectangle((left * more, bowl - round(size * 0.06) * more, (left + line) * more - 1, bowl), fill=255)
    shade = Image.new("RGB", (1, big))
    for y in range(big):
        at = min(1.0, max(0.0, (y / big - 0.35) / 0.45))
        shade.putpixel((0, y), tuple(round(a + (b - a) * at) for a, b in zip((248, 250, 255), (164, 192, 255))))
    dark = mark.filter(ImageFilter.GaussianBlur(big * 0.035)).point(lambda v: v * 0.7)
    picture.paste((10, 14, 32), mask=dark)
    picture.paste(shade.resize((big, big)), mask=mark)
    return picture.resize((size, size), Image.BOX)


def main() -> int:
    from PIL import Image
    far, near = scene("n=1", "n=1&t=1")
    OUT.mkdir(exist_ok=True)
    for size in (16, 20, 24, 32, 40, 48, 64, 256, 824, 1024):
        picture = tiny(size) if size <= 24 else (near if size <= 64 else far).resize((size, size), Image.LANCZOS)
        picture.save(OUT / f"{size}.png", optimize=True)
    print("Drawn. Now run: python scripts/brand.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
