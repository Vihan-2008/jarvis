"""Make the logo's master files from jcc/icon.py and its pictures (jcc/logo, drawn by scripts/logo_pictures.py):  python scripts/brand.py [--check]

  docs/brand/    the logo for every place: SVG and PNG (see README.md there)
  website/       its logo and tab icon
  jcc/static/    the one beside the name in the window
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jcc import icon  # noqa: E402

PICTURES = {"icon-1024.png": (1024, "tile"), "icon-mac-1024.png": (1024, "mac"), "icon-phone-1024.png": (1024, "full"), "icon-phone-512.png": (512, "full"),
            "icon-phone-192.png": (192, "full"), "icon-phone-180.png": (180, "full"), "mark-on-dark-1024.png": (1024, "dark"), "mark-on-light-1024.png": (1024, "light")}


def files(large: bool = True) -> dict[str, bytes]:
    drawn = {"docs/brand/icon.svg": icon.svg("tile"), "docs/brand/icon-small.svg": icon.svg("tile", 16), "docs/brand/icon-mac.svg": icon.svg("mac"), "docs/brand/icon-phone.svg": icon.svg("full"),
             "docs/brand/mark-on-dark.svg": icon.svg("dark"), "docs/brand/mark-on-light.svg": icon.svg("light"),
             "website/assets/logo.svg": icon.svg("tile", 64), "website/favicon.svg": icon.svg("tile", 48)}
    made = {name: text.encode() for name, text in drawn.items()}
    made["docs/brand/jarvis.ico"], made["jcc/static/logo.png"] = icon.icons(), icon.png(64, "tile")
    return made | {"docs/brand/" + name: icon.png(*how) for name, how in PICTURES.items() if large or how[0] < 200}


def main() -> int:
    made = files(large="--check" not in sys.argv)     # (the large pictures take a while; they come from the same numbers as the small ones)
    stale = [name for name, data in made.items() if not (ROOT / name).is_file() or (ROOT / name).read_bytes().replace(b"\r\n", b"\n") != data.replace(b"\r\n", b"\n")]
    if "--check" in sys.argv:
        print("Out of date: " + ", ".join(stale) if stale else "The logo files are current.")
        return 1 if stale else 0
    for name, data in made.items():
        path = ROOT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    print("Written: " + (", ".join(stale) or "nothing had changed"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
