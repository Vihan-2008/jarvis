"""The app's icons, made from the logo in docs/brand/ (or another folder). Run again whenever the logo changes: python mobile/scripts/icons.py [folder]"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parents[1]
BRAND, OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE.parent / "docs" / "brand", HERE / "assets"


def placed(mark: Image.Image, size: int, part: float) -> Image.Image:
    """The mark in the middle of a clear square, `part` of it across."""
    mark = mark.crop(mark.getbbox())
    scale = size * part / max(mark.size)
    mark = mark.resize((round(mark.width * scale), round(mark.height * scale)), Image.LANCZOS)
    square = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    square.paste(mark, ((size - mark.width) // 2, (size - mark.height) // 2))
    return square


def floating(picture: Image.Image, size: int, part: float) -> Image.Image:
    """The whole picture smaller, its edges fading out. Android cuts its own shape out of the middle two thirds and moves what is behind."""
    across = round(size * part)
    soft = Image.new("L", (across, across), 0)
    ImageDraw.Draw(soft).rectangle((across * 0.05, across * 0.05, across * 0.95, across * 0.95), fill=255)
    small = picture.resize((across, across), Image.LANCZOS).convert("RGBA")
    small.putalpha(soft.filter(ImageFilter.GaussianBlur(across * 0.02)))
    square = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    square.paste(small, ((size - across) // 2, (size - across) // 2))
    return square


def main() -> None:
    OUT.mkdir(exist_ok=True)
    phone = Image.open(BRAND / "icon-phone-1024.png").convert("RGB")
    phone.save(OUT / "icon.png")
    floating(phone, 1024, 0.64).save(OUT / "adaptive.png")
    dark, light = (Image.open(BRAND / f"mark-on-{page}-1024.png").convert("RGBA") for page in ("dark", "light"))
    white = Image.merge("RGBA", [Image.new("L", dark.size, 255)] * 3 + [dark.getchannel("A")])
    placed(white, 1024, 0.46).save(OUT / "mono.png")
    placed(white, 96, 0.9).save(OUT / "notify.png")
    for mark, page in ((dark, "dark"), (light, "light")):
        placed(mark, 600, 0.8).save(OUT / f"splash-{page}.png")
        for times, end in ((1, ""), (2, "@2x"), (3, "@3x")):
            placed(mark, 64 * times, 1).save(OUT / f"mark-{page}{end}.png")


if __name__ == "__main__":
    main()
