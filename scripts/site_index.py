"""Tell search engines which pages the website has: python scripts/site_index.py website

Run by .github/workflows/pages.yml once the site is live. It gives the addresses in sitemap.xml to IndexNow, which passes
them to Bing and the other search engines that take part. The file website/<key>.txt shows that whoever asks owns the site.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

SERVICE = "https://api.indexnow.org/indexnow"


def request(site: Path) -> dict:
    """What is sent: the site's host, its key and where that lies, and every page of the sitemap."""
    pages = re.findall(r"<loc>([^<]+)</loc>", (site / "sitemap.xml").read_text(encoding="utf-8"))
    key = next(path.stem for path in sorted(site.glob("*.txt")) if re.fullmatch(r"[0-9a-f]{32}", path.stem))
    return {"host": pages[0].split("/")[2], "key": key, "keyLocation": f"{pages[0]}{key}.txt", "urlList": pages}


def main(argv: list[str]) -> int:
    body = json.dumps(request(Path(argv[0] if argv else "website"))).encode()
    asked = urllib.request.Request(SERVICE, data=body, headers={"Content-Type": "application/json; charset=utf-8"})
    with urllib.request.urlopen(asked, timeout=20) as answer:
        print("IndexNow answered", answer.status)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
