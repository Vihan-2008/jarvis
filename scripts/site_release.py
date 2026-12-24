"""Bring the website up to date for a release: python scripts/site_release.py

1. Add the release at the top of website/releases.json: its version, date (YYYY-MM-DD) and what is new, in plain words.
2. Run this. It writes the version and what is new into the pages, and copies the holograms from the app.
3. Commit website/ with the release.

--check changes nothing and ends with 1 when any of that is still to do. The download buttons need no change: they always
point to the latest release on GitHub.
"""
from __future__ import annotations

import html
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHOWN = 3                                                                    # how many releases the download page tells about
COPIES = {"nova-core.js": "hologram.js", "feedback.js": "feedback.js", "feedback.css": "feedback.css"}      # and jcc/static/holo as it is, into assets/holo
MONTHS = "January February March April May June July August September October November December".split()


def day(text: str) -> str:
    when = date.fromisoformat(text)
    return f"{when.day} {MONTHS[when.month - 1]} {when.year}"


def blocks(releases: list[dict]) -> dict[str, str]:
    news = ""
    for one in releases[:SHOWN]:
        points = "".join(f"\n            <li>{html.escape(point, quote=False)}</li>" for point in one["new"])
        news += (f'\n        <div><dt>{html.escape(one["version"])} <small>{day(one["date"])}</small></dt>'
                 f"<dd>\n          <ul>{points}\n          </ul></dd></div>")
    return {"version": f'Version {html.escape(releases[0]["version"])}', "news": news + "\n      "}


def wanted(root: Path) -> dict[Path, str | bytes]:
    """Every file this keeps up to date, with what it should hold."""
    site = root / "website"
    releases = json.loads((site / "releases.json").read_text(encoding="utf-8"))
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    if not releases or releases[0]["version"] != version:
        raise SystemExit(f"website/releases.json does not start with version {version}. Add it at the top, with its date and what is new.")
    files = {site / "assets" / copy: (root / "jcc" / "static" / name).read_text(encoding="utf-8") for name, copy in COPIES.items()}
    for path in sorted((root / "jcc" / "static" / "holo").glob("*.*")):
        files[site / "assets" / "holo" / path.name] = path.read_bytes() if path.suffix == ".webp" else path.read_text(encoding="utf-8")
    for page in sorted(site.glob("*.html")):
        text = page.read_text(encoding="utf-8")
        for name, inside in blocks(releases).items():
            text = re.sub(rf"(<!-- release:{name} -->).*?(<!-- /release:{name} -->)", lambda m: m[1] + inside + m[2], text, flags=re.S)
        text = re.sub(r'("softwareVersion": ")[^"]*', lambda m: m[1] + releases[0]["version"], text)      # (what search engines read)
        files[page] = text
    return files


def main(argv: list[str], root: Path = ROOT) -> int:
    old = [(path, held) for path, held in wanted(root).items()
           if not path.exists() or (path.read_bytes() if isinstance(held, bytes) else path.read_text(encoding="utf-8")) != held]
    if "--check" in argv:
        for path, _ in old:
            print("Out of date:", path.relative_to(root).as_posix())
        return 1 if old else 0
    for path, held in old:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(held if isinstance(held, bytes) else held.encode("utf-8"))
        print("Updated", path.relative_to(root).as_posix())
    print("The website is up to date.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
