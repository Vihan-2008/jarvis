"""The website's pages: each can be found, says what it is, and links only to what is there."""
import importlib.util
import json
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag, urljoin

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "website"
BASE = "https://vihan-2008.github.io/jarvis/"
GOOGLE = "googled08b8f77ee16fdbf.html"                     # not a page: Google reads it to know the site is ours
PAGES = {path.relative_to(SITE).as_posix(): path.read_text(encoding="utf-8") for path in [*SITE.glob("*.html"), SITE / "phone" / "index.html"] if path.name != GOOGLE}


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.ids, self.h1, self.loads = [], set(), 0, []
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "h1":
            self.h1 += 1
        if tag == "a":
            self.links.append(a["href"])
        if tag in ("script", "img", "source") and (a.get("src") or a.get("srcset")):
            self.loads.append(a.get("src") or a.get("srcset"))
        if tag == "link" and a.get("rel") in ("stylesheet", "icon"):
            self.loads.append(a["href"])
        if "style" in a or any(name.startswith("on") for name in a):
            raise AssertionError(f"an inline style or script on <{tag}>: the Content-Security-Policy stops it")


READ = {name: Page(text) for name, text in PAGES.items()}


def address(name):
    return BASE + name.removesuffix("index.html")


class SitePagesTest(unittest.TestCase):
    def one(self, pattern, name):
        found = re.findall(pattern, PAGES[name], re.S)
        self.assertEqual(len(found), 1, (name, pattern))
        return found[0]

    def test_every_page_has_a_title_a_description_and_a_heading_of_its_own(self):
        seen = set()
        for name in PAGES:
            title, about = self.one(r"<title>(.*?)</title>", name), self.one(r'name="description" content="(.*?)"', name)
            self.assertNotIn(title, seen, name)
            self.assertNotIn(about, seen, name)
            seen |= {title, about}
            self.assertLessEqual(len(title), 70, name)
            self.assertLessEqual(len(about), 200, name)
            self.assertEqual(self.one(r'og:title" content="(.*?)"', name), title)
            self.assertEqual(READ[name].h1, 1, name)

    def test_the_sitemap_lists_every_page_but_the_one_for_lost_visitors(self):
        listed = re.findall(r"<loc>(.*?)</loc>", (SITE / "sitemap.xml").read_text(encoding="utf-8"))
        self.assertEqual(sorted(listed), sorted(address(name) for name in PAGES if name != "404.html"))
        for name in PAGES:
            if name != "404.html":
                self.assertEqual(self.one(r'rel="canonical" href="(.*?)"', name), address(name))

    def test_every_link_and_file_of_the_site_is_there(self):
        for name, page in READ.items():
            for link in page.links + page.loads:
                whole, part = urldefrag(urljoin(address(name), link))
                if not whole.startswith(BASE):
                    self.assertNotIn(link, page.loads, (name, "loads something from another host"))
                    continue
                path = whole[len(BASE):]
                path = path + "index.html" if path == "" or path.endswith("/") else path
                self.assertTrue((SITE / path).is_file(), (name, link))
                if part:
                    self.assertIn(part, READ[path].ids, (name, link))

    def test_what_search_engines_read_is_whole_and_claims_no_reviews(self):
        for name, text in PAGES.items():
            for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S):
                self.assertEqual(json.loads(block)["@context"], "https://schema.org", name)
            self.assertNotRegex(text, "aggregateRating|reviewCount")

    def test_every_page_counts_visits_and_says_so(self):
        for name, text in PAGES.items():
            self.assertIn("assets/visits.js", text, name)
            self.assertIn("privacy.html#website", text, name)

    def test_the_file_google_asks_for_is_as_google_made_it(self):
        self.assertEqual((SITE / GOOGLE).read_text(encoding="utf-8").strip(), "google-site-verification: " + GOOGLE)

    def test_the_settings_hold_nothing_but_the_two_public_names(self):
        held = json.loads((SITE / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(set(held), {"visits", "feedback"})
        self.assertRegex(held["visits"], r"^([a-z0-9][a-z0-9-]{1,49})?$")
        self.assertRegex(held["feedback"], r"^([0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})?$")

    def test_search_engines_are_told_of_every_page_with_the_key_that_lies_on_the_site(self):
        spec = importlib.util.spec_from_file_location("site_index", ROOT / "scripts" / "site_index.py")
        site_index = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(site_index)
        asked = site_index.request(SITE)
        self.assertEqual((asked["host"], len(asked["urlList"])), ("vihan-2008.github.io", len(PAGES) - 1))
        self.assertEqual((SITE / asked["keyLocation"][len(BASE):]).read_text(encoding="utf-8"), asked["key"])


if __name__ == "__main__":
    unittest.main()
