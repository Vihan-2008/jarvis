"""Write how big each download is under the website's download buttons: python scripts/site_sizes.py <website folder>

.github/workflows/pages.yml runs this on the copy it is about to put live, so the sizes are those of the latest release,
which is what the buttons download, and a visitor's browser asks nobody for them. A size that cannot be read is left out;
the page is put live either way.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path


def latest() -> dict[str, int]:
    """The latest release's files: {name: bytes}."""
    address = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/releases/latest"       # (GitHub sets it in a workflow)
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "jarvis-website"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    with urllib.request.urlopen(urllib.request.Request(address, headers=headers), timeout=30) as answer:
        return {one["name"]: int(one["size"]) for one in json.load(answer)["assets"]}


def words(size: int) -> str:
    return f"{max(1, round(size / 1_000_000))} MB"


def filled(text: str, sizes: dict[str, int]) -> str:
    return re.sub(r"(<!-- size:([\w.-]+) -->).*?(<!-- /size -->)",
                  lambda m: m[1] + (words(sizes[m[2]]) if sizes.get(m[2]) else "") + m[3], text, flags=re.S)


def main(argv: list[str], read=latest) -> int:
    page = Path(argv[0]) / "download.html"
    try:
        sizes = read()
    except (OSError, ValueError, KeyError, TypeError) as problem:
        print(f"The sizes could not be read, so the page shows none: {problem}")
        return 0
    page.write_text(filled(page.read_text(encoding="utf-8"), sizes), encoding="utf-8", newline="\n")
    print("Sizes:", ", ".join(f"{name} {words(size)}" for name, size in sorted(sizes.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["website"]))
