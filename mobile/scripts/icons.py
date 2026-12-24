"""The app's icons, made from the logo in docs/brand/. Run again whenever the logo changes: python mobile/scripts/icons.py"""
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parents[1]
BRAND, OUT = HERE.parent / "docs" / "brand", HERE / "assets"


def placed(mark: Image.Image, size: int, part: float) -> Image.Image:
    """The mark in the middle of a clear square, `part` of it across."""
    mark = mark.crop(mark.getbbox())
    scale = size * part / max(mark.size)
    mark = mark.resize((round(mark.width * scale), round(mark.height * scale)), Image.LANCZOS)
    square = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    square.paste(mark, ((size - mark.width) // 2, (size - mark.height) // 2))
    return square


def main() -> None:
    OUT.mkdir(exist_ok=True)
    Image.open(BRAND / "icon-phone-1024.png").convert("RGB").save(OUT / "icon.png")
    dark, light = (Image.open(BRAND / f"mark-on-{page}-1024.png").convert("RGBA") for page in ("dark", "light"))
    white = Image.merge("RGBA", [Image.new("L", dark.size, 255)] * 3 + [dark.getchannel("A")])
    placed(dark, 1024, 0.42).save(OUT / "adaptive.png")
    placed(white, 1024, 0.42).save(OUT / "mono.png")
    placed(white, 96, 0.8).save(OUT / "notify.png")
    for mark, page in ((dark, "dark"), (light, "light")):
        placed(mark, 600, 0.8).save(OUT / f"splash-{page}.png")
        for times, end in ((1, ""), (2, "@2x"), (3, "@3x")):
            placed(mark, 64 * times, 1).save(OUT / f"mark-{page}{end}.png")


if __name__ == "__main__":
    main()
