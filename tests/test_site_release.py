"""The website's release step: the version and what is new reach the pages, and a release that was not written down is refused."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("site_release", ROOT / "scripts" / "site_release.py")
site_release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_release)


class SiteReleaseTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "website" / "assets").mkdir(parents=True)
        (self.root / "jcc" / "static").mkdir(parents=True)
        for name in site_release.COPIES:
            (self.root / "jcc" / "static" / name).write_text(name, encoding="utf-8")
        (self.root / "jcc" / "static" / "holo").mkdir()
        (self.root / "jcc" / "static" / "holo" / "one.js").write_text("one", encoding="utf-8")
        (self.root / "jcc" / "static" / "holo" / "one.webp").write_bytes(b"\xffone\r\n")
        (self.root / "VERSION").write_text("1.0.0\n", encoding="utf-8")
        self.page = self.root / "website" / "index.html"
        self.page.write_text("<p><!-- release:version -->old<!-- /release:version --></p><dl><!-- release:news --><!-- /release:news --></dl>"
                             '<script type="application/ld+json">{"softwareVersion": "0.9"}</script>',
                             encoding="utf-8")
        self.releases([{"version": "1.0.0", "date": "2026-12-24", "new": ["Tea & <cake>"]}])

    def releases(self, entries):
        (self.root / "website" / "releases.json").write_text(json.dumps(entries), encoding="utf-8")

    def test_the_pages_say_what_was_released(self):
        self.assertEqual(site_release.main(["--check"], self.root), 1)
        self.assertEqual(site_release.main([], self.root), 0)
        text = self.page.read_text(encoding="utf-8")
        self.assertIn("Version 1.0.0<", text)
        self.assertIn("24 December 2026", text)
        self.assertIn('{"softwareVersion": "1.0.0"}', text)
        self.assertIn("Tea &amp; &lt;cake&gt;", text)
        self.assertEqual((self.root / "website" / "assets" / "hologram.js").read_text(encoding="utf-8"), "nova-core.js")
        self.assertEqual((self.root / "website" / "assets" / "holo" / "one.js").read_text(encoding="utf-8"), "one")
        self.assertEqual((self.root / "website" / "assets" / "holo" / "one.webp").read_bytes(), b"\xffone\r\n")
        self.assertEqual(site_release.main(["--check"], self.root), 0)

    def test_a_release_that_was_not_written_down_is_refused(self):
        self.releases([{"version": "0.1.58", "date": "2026-12-22", "new": []}])
        with self.assertRaises(SystemExit):
            site_release.main([], self.root)


if __name__ == "__main__":
    unittest.main()
