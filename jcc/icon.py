"""JARVIS's logo: a J that holds a light. The hologram in the window can be changed; the logo stays the same.

Everything is drawn from the few numbers below, in memory, so each size is sharp and no image files are needed.

  ico(size)         a Windows icon file with one size; icons() is the file with every size Windows asks for
  png(size, shape)  a PNG image
  svg(shape)        the same drawing as an SVG (docs/brand and the website are made with these: scripts/brand.py)

  shape  'tile'  a rounded square that fills the picture (Windows, the tray, the website)
         'mac'   the same with the margin a Mac icon has around it
         'full'  a square to its edges: phones cut their own shape out of it
         'light' and 'dark'  the mark alone, with no background, for a light or a dark page
"""
from __future__ import annotations

import struct
import zlib

INK, PAPER, LIGHT, LIGHT_ON_PAPER = (20, 22, 30), (246, 243, 236), (255, 160, 86), (224, 108, 36)
TOP = (34, 38, 50)                                    # (the tile is a little lighter at its top)
# The mark, on a 64 by 64 sheet: the middle of the bowl, the bowl's radius, the line's width, the stem's top, the light.
CX, CY, BOWL, LINE, STEM, BALL = 30.0, 36.0, 18.5, 9.2, 7.0, 9.6
MIDDLE = (30.0, 33.15)                                # the middle of its outline, which goes in the middle of the tile
CORNER = 0.225                                        # of the tile's width
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)


def _layout(size: int, shape: str) -> tuple[float, float]:
    """(the empty margin around the tile, the size of the mark's sheet), as parts of the picture's width."""
    margin = 100 / 1024 if shape == "mac" else 0.0
    if shape in ("light", "dark"):
        return 0.0, 1.12
    mark = 0.70 if shape == "full" else 0.94 if size <= 24 else 0.86 if size <= 48 else 0.76     # (larger when small, to stay clear)
    return margin, mark * (1 - 2 * margin)


def pixels(size: int, shape: str = "tile") -> bytearray:
    """The picture as red, green, blue, alpha bytes from the top-left corner. Edges are smoothed by their distance."""
    margin, sheet = _layout(size, shape)
    unit = size * sheet / 64                          # pixels for one step on the sheet
    left, top = size / 2 - MIDDLE[0] * unit, size / 2 - MIDDLE[1] * unit
    cx, cy, bowl, half, stem, ball = left + CX * unit, top + CY * unit, BOWL * unit, LINE * unit / 2, top + STEM * unit, BALL * unit
    if size <= 48:                                    # small: the stem, the top and the bowl's rim sit on whole pixels, so they are crisp
        half = max(1, round(2 * half)) / 2
        cx += round(cx + bowl - half) - (cx + bowl - half)
        cy, stem = float(round(cy)), float(round(stem))
    edge, radius = size / 2 - margin * size, 0.0 if shape == "full" else CORNER * (1 - 2 * margin) * size
    bare = shape in ("light", "dark")
    line, light = (INK, LIGHT_ON_PAPER) if shape == "light" else (PAPER, LIGHT)
    out = bytearray(size * size * 4)
    mark = range(max(0, int(cx - bowl - half - 2)), min(size, int(cx + bowl + half + 3)))
    for row in range(size):
        y = row + 0.5
        down = min(1.0, max(0.0, (y - margin * size) / (2 * edge)))
        ground = tuple(a + (b - a) * down for a, b in zip(TOP, INK))
        qy = abs(y - size / 2) - edge + radius
        if bare:
            columns = mark
        else:                                         # what is only background is filled in at once; the rest is worked out below
            side = min(size, int(margin * size + (radius if qy > -2 else 0) + 3)) if shape != "full" and qy < radius + 2 else 0
            out[row * size * 4:(row + 1) * size * 4] = bytes((*(round(part) for part in ground), 255)) * size
            columns = sorted({*range(side), *range(size - side, size), *mark}) if qy < radius + 2 else ()
            if qy >= radius + 2:
                out[row * size * 4:(row + 1) * size * 4] = bytes(size * 4)
        for column in columns:
            x, at = column + 0.5, (row * size + column) * 4
            if bare:
                red, green, blue, alpha = 0.0, 0.0, 0.0, 0.0
            else:
                qx = abs(x - size / 2) - edge + radius
                if qx > 0 and qy > 0:
                    away = (qx * qx + qy * qy) ** 0.5 - radius
                else:
                    away = (qx if qx > qy else qy) - radius
                alpha = 1.0 if shape == "full" else min(1.0, max(0.0, 0.5 - away))
                if not alpha:
                    out[at:at + 4] = b"\x00\x00\x00\x00"
                    continue
                red, green, blue = ground
            dx, dy = x - cx, y - cy
            if y >= stem - 1 and -bowl - half - 1 < dx < bowl + half + 1:
                far = (dx * dx + dy * dy) ** 0.5
                ring = max(abs(far - bowl) - half, -dy)                              # the lower half of the bowl
                post = max(abs(dx - bowl) - half, stem - y, dy - 1)                  # and the stem that stands on it
                on = min(1.0, max(0.0, 0.5 - min(ring, post)))
                lit = min(1.0, max(0.0, 0.5 - (far - ball)))
                for amount, colour in ((on, line), (lit, light)):
                    if amount:
                        if bare:
                            red, green, blue, alpha = *colour, max(alpha, amount)
                        else:
                            red, green, blue = (a + (b - a) * amount for a, b in zip((red, green, blue), colour))
            out[at:at + 4] = bytes((round(red), round(green), round(blue), round(alpha * 255)))
    return out


def _bitmap(size: int) -> bytes:
    """One picture as a Windows icon keeps it: blue, green, red, alpha, the bottom row first."""
    picture = pixels(size)
    picture[0::4], picture[2::4] = picture[2::4], picture[0::4]
    turned = b"".join(picture[row * size * 4:(row + 1) * size * 4] for row in range(size - 1, -1, -1))
    mask = b"\x00" * (((size + 31) // 32) * 4 * size)
    return struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, len(turned) + len(mask), 0, 0, 0, 0) + turned + mask


def _file(images: list[tuple[int, bytes]]) -> bytes:
    listed, at = b"", 6 + 16 * len(images)
    for size, image in images:
        listed += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), at)
        at += len(image)
    return struct.pack("<HHH", 0, 1, len(images)) + listed + b"".join(image for _, image in images)


def ico(size: int = 32) -> bytes:
    """A Windows .ico holding one image of size x size pixels."""
    return _file([(size, _bitmap(size))])


def icons() -> bytes:
    """A Windows .ico with every size Windows shows, each drawn for itself."""
    return _file([(size, png(size, "tile") if size >= 256 else _bitmap(size)) for size in SIZES])


def png(size: int = 512, shape: str = "mac") -> bytes:
    """A PNG image of size x size pixels, with transparency."""
    picture = pixels(size, shape)
    rows = b"".join(b"\x00" + picture[row * size * 4:(row + 1) * size * 4] for row in range(size))      # (no filter on any row)

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


def svg(shape: str = "tile", size: int = 512) -> str:
    """The drawing as an SVG. size: how large it will be shown (a small one has a larger mark)."""
    def colour(rgb):
        return "#%02x%02x%02x" % rgb

    def n(value):
        return f"{value:.3f}".rstrip("0").rstrip(".")
    margin, sheet = _layout(size, shape)
    line, light = (INK, LIGHT_ON_PAPER) if shape == "light" else (PAPER, LIGHT)
    unit, ground = sheet, ""
    left, top = 32 - MIDDLE[0] * unit, 32 - MIDDLE[1] * unit
    if shape not in ("light", "dark"):
        edge, width = margin * 64, 64 - 2 * margin * 64
        corner = "" if shape == "full" else f' rx="{n(CORNER * width)}"'
        ground = (f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{colour(TOP)}"/><stop offset="1" stop-color="{colour(INK)}"/></linearGradient></defs>'
                  f'<rect x="{n(edge)}" y="{n(edge)}" width="{n(width)}" height="{n(width)}"{corner} fill="url(#g)"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="JARVIS">{ground}'
            f'<g transform="translate({n(left)} {n(top)}) scale({n(unit)})">'
            f'<path d="M{n(CX + BOWL)} {n(STEM)}V{n(CY)}a{n(BOWL)} {n(BOWL)} 0 0 1-{n(2 * BOWL)} 0" fill="none" stroke="{colour(line)}" stroke-width="{n(LINE)}"/>'
            f'<circle cx="{n(CX)}" cy="{n(CY)}" r="{n(BALL)}" fill="{colour(light)}"/></g></svg>\n')


if __name__ == "__main__":                            # python -m jcc.icon <file.png> [size]   (the Mac installer's icons)
    import sys
    with open(sys.argv[1], "wb") as out:
        out.write(png(int(sys.argv[2]) if len(sys.argv) > 2 else 512))
