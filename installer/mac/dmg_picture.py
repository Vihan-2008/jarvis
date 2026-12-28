"""Draws the picture behind the disk image's window (JARVIS.dmg): installer/mac/dmg.png and dmg@2x.png.

    python installer/mac/dmg_picture.py        (needs Pillow; run it again after changing the words, and commit both)

Finder writes the app's name under its icon itself, black on a light Mac and white on a dark one, so that part of the
picture is a grey in the middle on which both can be read.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
WIDTH, HEIGHT = 640, 460
FONTS = Path("C:/Windows/Fonts")
TEXT = [("Double-click to install", "SegUIVar.ttf", 26, "#f3f3f2", 304)]
HELP = [[("If your Mac says JARVIS was not opened:", True), (" press Done, then open System Settings,", False)],
        [("choose Privacy & Security, scroll down and press ", False), ("Open Anyway", True), (".", False)]]


def draw(scale: int) -> Image.Image:
    s = scale
    picture = Image.new("RGB", (WIDTH * s, HEIGHT * s), "#060608")
    glow = Image.new("RGBA", picture.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((150 * s, 0, 490 * s, 330 * s), fill=(90, 96, 110, 70))
    picture.paste(glow.filter(ImageFilter.GaussianBlur(60 * s)), (0, 0), glow.filter(ImageFilter.GaussianBlur(60 * s)))
    # The light the app stands in: strongest where its name is.
    light = Image.new("RGB", picture.size)
    pen = ImageDraw.Draw(light)
    for y in range(HEIGHT * s):
        part = min(1.0, max(0.0, (y / s - 60) / 130))
        pen.line((0, y, WIDTH * s, y), fill=tuple(round(a + (b - a) * part) for a, b in zip((38, 40, 46), (139, 141, 147))))
    where = Image.new("L", picture.size, 0)
    ImageDraw.Draw(where).rounded_rectangle((214 * s, 58 * s, 426 * s, 250 * s), radius=60 * s, fill=255)
    picture.paste(light, (0, 0), where.filter(ImageFilter.GaussianBlur(17 * s)))
    pen = ImageDraw.Draw(picture)
    for words, font, size, color, y in TEXT:
        face = ImageFont.truetype(str(FONTS / font), size * s)
        face.set_variation_by_name("Semibold Display")
        pen.text((WIDTH * s / 2, y * s), words, font=face, fill=color, anchor="mm")
    for row, pieces in enumerate(HELP):
        faces = {bold: ImageFont.truetype(str(FONTS / ("segoeuib.ttf" if bold else "segoeui.ttf")), int(13.5 * s)) for bold in (True, False)}
        x = (WIDTH * s - sum(pen.textlength(words, font=faces[bold]) for words, bold in pieces)) / 2
        for words, bold in pieces:
            pen.text((x, (364 + 23 * row) * s), words, font=faces[bold], fill="#f3f3f2" if bold else "#b4b4b3", anchor="lm")
            x += pen.textlength(words, font=faces[bold])
    return picture


if __name__ == "__main__":
    draw(1).save(HERE / "dmg.png", optimize=True, dpi=(72, 72))
    draw(2).save(HERE / "dmg@2x.png", optimize=True, dpi=(144, 144))
