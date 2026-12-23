"""JARVIS's logo: the J of its lettering on the rings of light its hologram stands on. The hologram can be changed; the logo stays.

The pictures are in jcc/logo, one for each size that matters, each drawn for its size (scripts/logo_pictures.py). Here they
get their shape, with nothing but Python itself:

  ico(size)         a Windows icon file with one size; icons() is the file with every size Windows asks for
  png(size, shape)  a PNG image
  svg(shape, size)  the same as an SVG (docs/brand and the website are made with these: scripts/brand.py)

  shape  'tile'  a rounded square that fills the picture (Windows, the tray, the website)
         'mac'   the same with the margin a Mac icon has around it
         'full'  a square to its edges: phones cut their own shape out of it
         'light' and 'dark'  the J alone, with no background, for a light or a dark page
"""
from __future__ import annotations

import base64
import functools
import struct
import zlib
from pathlib import Path

ART = Path(__file__).with_name("logo")
DRAWN = (16, 20, 24, 32, 40, 48, 64, 256, 824, 1024)
SIZES = DRAWN[:-2]                                    # what a Windows icon file holds
CORNER, MARGIN = 0.225, 100 / 1024                    # of the tile's width; of a Mac icon's
INKS = {"dark": ((255, 255, 255), (143, 176, 255)), "light": ((18, 26, 51), (47, 79, 214))}          # the J alone: its top, its foot
# The J alone, on a 64 by 64 sheet: the middle of its bowl, the bowl's radius, half its line, where its top is, how high its hook reaches.
CX, CY, BOWL, HALF, TOP, HOOK = 32.0, 41.0, 13.5, 5.2, 4.7, 3.5


@functools.lru_cache(maxsize=4)
def _read(size: int) -> bytes:
    """One drawn picture as red, green, blue bytes."""
    data, at, packed = (ART / f"{size}.png").read_bytes(), 8, b""
    while at < len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        if kind == b"IHDR" and data[at + 16:at + 21] != b"\x08\x02\x00\x00\x00":
            raise ValueError("the logo's pictures are kept as plain 8-bit RGB")
        if kind == b"IDAT":
            packed += data[at + 8:at + 8 + length]
        at += length + 12
    raw, wide = zlib.decompress(packed), size * 3
    out, above = bytearray(), bytearray(wide)
    for start in range(0, len(raw), wide + 1):
        how, line = raw[start], bytearray(raw[start + 1:start + 1 + wide])
        if how == 2:
            line = bytearray((a + b) & 255 for a, b in zip(line, above))
        elif how:
            for i in range(wide):
                left, corner = (line[i - 3], above[i - 3]) if i > 2 else (0, 0)
                if how == 1:
                    guess = left
                elif how == 3:
                    guess = (left + above[i]) >> 1
                else:
                    a, b, c = abs(above[i] - corner), abs(left - corner), abs(left + above[i] - 2 * corner)
                    guess = left if a <= b and a <= c else above[i] if b <= c else corner
                line[i] = (line[i] + guess) & 255
        out += line
        above = line
    return bytes(out)


def _art(size: int) -> bytes:
    """The picture at any size: the one drawn for it, or a larger one made smaller, each pixel the average of what it covers."""
    if size in DRAWN:
        return _read(size)
    whole = next((one for one in DRAWN if one >= size), DRAWN[-1])
    picture, step = _read(whole), whole / size
    spans = []
    for i in range(size):
        a, b = i * step, min(whole, (i + 1) * step)
        spans.append([(j, min(b, j + 1) - max(a, j)) for j in range(int(a), min(whole, int(b - 1e-9) + 1))])
    rows, out = {}, bytearray()
    for down in spans:
        total = [0.0] * (size * 3)
        for j, part in down:
            if j not in rows:
                line = picture[j * whole * 3:(j + 1) * whole * 3]
                rows[j] = [sum(line[x * 3 + c] * w for x, w in span) for span in spans for c in range(3)]
            total = [a + b * part for a, b in zip(total, rows[j])]
        for j in [j for j in rows if j < down[-1][0]]:
            del rows[j]
        out += bytes(min(255, round(v / (step * step))) for v in total)
    return bytes(out)


def pixels(size: int, shape: str = "tile") -> bytearray:
    """The picture as red, green, blue, alpha bytes from the top-left corner. Edges are smoothed by their distance."""
    if shape in INKS:
        return _alone(size, shape)
    edge = round(MARGIN * size) if shape == "mac" else 0
    wide = size - 2 * edge
    art, radius = _art(wide), 0.0 if shape == "full" else CORNER * wide
    out = bytearray(size * size * 4)
    for row in range(wide):
        line = bytearray(b"\xff" * (wide * 4))
        for part in range(3):
            line[part::4] = art[row * wide * 3 + part:(row + 1) * wide * 3:3]
        high = radius - min(row + 0.5, wide - row - 0.5)
        for column in range(int(radius) + 1 if high > 0 else 0):
            far = max(0.0, radius - column - 0.5)
            alpha = min(1.0, max(0.0, 0.5 - ((far * far + high * high) ** 0.5 - radius)))
            for x in (column, wide - 1 - column):
                if alpha < 1:
                    line[x * 4:x * 4 + 4] = bytes((*line[x * 4:x * 4 + 3], round(alpha * 255))) if alpha else bytes(4)
        at = ((row + edge) * size + edge) * 4
        out[at:at + wide * 4] = line
    return out


def _alone(size: int, shape: str) -> bytearray:
    unit, (first, last), out = 64 / size, INKS[shape], bytearray(size * size * 4)
    for row in range(size):
        y = (row + 0.5) * unit
        along = min(1.0, max(0.0, (y - TOP) / (CY + BOWL + HALF - TOP)))
        colour = [round(a + (b - a) * along) for a, b in zip(first, last)]
        for column in range(size):
            x = (column + 0.5) * unit
            if y > CY:
                far = abs(((x - CX) ** 2 + (y - CY) ** 2) ** 0.5 - BOWL) - HALF
            else:
                far = min(max(abs(x - CX - BOWL) - HALF, TOP - y), max(abs(x - CX + BOWL) - HALF, CY - HOOK - y))
            alpha = min(1.0, max(0.0, 0.5 - far / unit))
            if alpha:
                at = (row * size + column) * 4
                out[at:at + 4] = bytes((*colour, round(alpha * 255)))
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


@functools.lru_cache(maxsize=1)
def icons() -> bytes:
    """A Windows .ico with every size Windows shows, each drawn for itself."""
    return _file([(size, png(size, "tile") if size >= 256 else _bitmap(size)) for size in SIZES])


def png(size: int = 512, shape: str = "mac") -> bytes:
    """A PNG image of size x size pixels, with transparency."""
    picture, wide = bytes(pixels(size, shape)), size * 4
    rows, above = bytearray(), bytes(wide)
    for start in range(0, len(picture), wide):                             # (each row is kept as its difference from the one above)
        line = picture[start:start + wide]
        rows += b"\x02" + bytes((a - b) & 255 for a, b in zip(line, above))
        above = line

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def svg(shape: str = "tile", size: int = 512) -> str:
    """As an SVG. size: how large it will be shown. On a tile it carries the picture; the J alone is drawn as a line."""
    head = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="JARVIS">'
    if shape not in INKS:
        return head + f'<image width="64" height="64" href="data:image/png;base64,{base64.b64encode(png(size, shape)).decode()}"/></svg>\n'
    first, last = ("#%02x%02x%02x" % ink for ink in INKS[shape])
    return (head + f'<defs><linearGradient id="jarvis-j" gradientUnits="userSpaceOnUse" x1="0" y1="{TOP}" x2="0" y2="{CY + BOWL + HALF}"><stop stop-color="{first}"/>'
            f'<stop offset="1" stop-color="{last}"/></linearGradient></defs><path d="M{CX + BOWL} {TOP}V{CY}a{BOWL} {BOWL} 0 0 1-{2 * BOWL} 0v-{HOOK}" '
            f'fill="none" stroke="url(#jarvis-j)" stroke-width="{2 * HALF}"/></svg>\n')


if __name__ == "__main__":                            # python -m jcc.icon <file.png> [size]   (the Mac installer's icons)
    import sys
    with open(sys.argv[1], "wb") as out:
        out.write(png(int(sys.argv[2]) if len(sys.argv) > 2 else 512))
