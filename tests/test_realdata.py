"""What keeps the tests away from the real keys, registry, notes and sign-ins of the computer they run on (tests/realdata.py)."""
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jcc import config, secrets, system
from tests import realdata


class RealDataTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(realdata.REFUSED.__delitem__, slice(len(realdata.REFUSED), None))       # (these are meant to be refused)

    def test_no_key_is_saved_or_deleted_when_the_protection_was_switched_off(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("JCC_NO_CREDMAN", None)
            for platform in ("win32", "darwin", "linux"):
                if platform == "win32" and os.name != "nt":
                    continue
                with self.subTest(platform=platform), mock.patch.object(system, "PLATFORM", platform):
                    with self.assertRaises(realdata.RealData):
                        secrets.store("custom-test", "made-up")
                    with self.assertRaises(realdata.RealData):
                        secrets.delete("custom-test")

    def test_the_real_folders_are_not_written_to(self):
        name = "written-by-a-test.txt"
        for place in (config.data_home() / "JarvisCommand", Path.home() / ".codex", Path.home() / ".claude"):
            for change in (lambda: (place / name).write_text("x"), lambda: (place / name).unlink(), lambda: (place / "x-test").mkdir(),
                           lambda: os.replace(__file__ + ".none", place / name), lambda: sqlite3.connect(place / name)):
                with self.subTest(place=place), self.assertRaises(realdata.RealData):
                    change()
            self.assertFalse((place / name).exists())

    def test_folders_of_a_test_are_free(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "a.txt").write_text("x")
            os.replace(Path(folder) / "a.txt", Path(folder) / "b.txt")
            self.assertEqual((Path(folder) / "b.txt").read_text(), "x")

    @unittest.skipUnless(os.name == "nt", "the registry is Windows's")
    def test_the_registry_is_not_changed(self):
        import winreg
        with self.assertRaises(realdata.RealData):
            winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\JARVIS made by a test")


if __name__ == "__main__":
    unittest.main()
