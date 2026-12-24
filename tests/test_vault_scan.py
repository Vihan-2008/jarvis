"""Listing the notes of a vault from its folder listings alone (jcc.vault.scan)."""
import os
import tempfile
import unittest
from pathlib import Path

from jcc.vault import scan


class ScanTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        for rel in ("One.md", "A/Two.MD", "A/B/Three.md", "A/picture.png", ".obsidian/four.md", "A/.tmp-five.md"):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_bytes(rel.encode())

    def test_every_note_with_when_it_changed_and_its_size(self):
        found = scan(self.root)
        self.assertEqual(set(found), {"One.md", "A/Two.MD", "A/B/Three.md"})
        status = (self.root / "One.md").stat()
        self.assertEqual(found["One.md"], (status.st_mtime_ns, status.st_size))

    def test_one_folder_or_every_kind_of_file(self):
        self.assertEqual(set(scan(self.root, "A/B")), {"A/B/Three.md"})
        self.assertIn("A/picture.png", scan(self.root, suffix=""))
        self.assertEqual(scan(self.root / "nowhere"), {})

    def test_a_link_to_elsewhere_is_not_followed(self):
        try:
            os.symlink(self.root / "A", self.root / "Link", target_is_directory=True)
        except OSError:
            self.skipTest("links cannot be made here")
        self.assertFalse(any(rel.startswith("Link/") for rel in scan(self.root)))


if __name__ == "__main__":
    unittest.main()
