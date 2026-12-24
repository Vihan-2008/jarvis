"""The download sizes on the website: filled in when it is put live, left out when they cannot be read."""
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("site_sizes", ROOT / "scripts" / "site_sizes.py")
site_sizes = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site_sizes)


class SiteSizesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site = Path(folder.name)
        self.page = self.site / "download.html"
        shutil.copy(ROOT / "website" / "download.html", self.page)

    def test_each_button_says_how_big_its_file_is(self):
        files = {"JARVIS-Setup.exe": 131_400_000, "JARVIS.dmg": 212_600_000}
        for _ in range(2):                      # (run again, it replaces what it wrote)
            self.assertEqual(site_sizes.main([str(self.site)], lambda: files), 0)
        text = self.page.read_text(encoding="utf-8")
        self.assertIn("<!-- size:JARVIS-Setup.exe -->131 MB<!-- /size -->", text)
        self.assertIn("<!-- size:JARVIS.dmg -->213 MB<!-- /size -->", text)

    def test_without_an_answer_the_page_stays_as_it_is(self):
        before = self.page.read_bytes()

        def fails():
            raise OSError("no network")
        self.assertEqual(site_sizes.main([str(self.site)], fails), 0)
        self.assertEqual(self.page.read_bytes(), before)
        self.assertNotIn(" MB<!--", before.decode("utf-8"), "the page in the source names no size: it would grow old")


if __name__ == "__main__":
    unittest.main()
