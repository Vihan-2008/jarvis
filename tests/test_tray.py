"""Tray helper: icon data and settings. The window itself is not opened here."""
import struct
import unittest
from types import SimpleNamespace

from jcc import tray


class TestTray(unittest.TestCase):
    def test_the_icon_file_holds_every_size(self):
        from jcc import icon
        data = tray.icon_bytes(48)
        reserved, kind, count = struct.unpack("<HHH", data[:6])
        self.assertEqual((reserved, kind, count), (0, 1, len(icon.SIZES)))
        end = 6 + 16 * count
        for number, size in enumerate(icon.SIZES):
            width, height, _, _, planes, bits, length, offset = struct.unpack("<BBBBHHII", data[6 + 16 * number:22 + 16 * number])
            self.assertEqual((width, height, planes, bits, offset), (size % 256, size % 256, 1, 32, end))
            end += length
            if size < 256:
                self.assertEqual(struct.unpack("<IiiHH", data[offset:offset + 16]), (40, size, size * 2, 1, 32))
        self.assertEqual(len(data), end)

    def test_the_logo_has_its_light_its_j_and_clear_corners_at_every_size(self):
        from jcc import icon
        for size in (16, 24, 48, 180):
            picture = icon.pixels(size)
            colours = {tuple(picture[at:at + 4]) for at in range(0, len(picture), 4)}
            self.assertIn((*icon.LIGHT, 255), colours, size)
            self.assertIn((*icon.PAPER, 255), colours, size)
            self.assertEqual(picture[3], 0, "the corners are see-through")
        self.assertEqual({icon.pixels(32, "full")[at] for at in range(3, 32 * 32 * 4, 4)}, {255}, "a phone cuts its own shape")

    def test_the_logo_files_are_the_ones_the_app_draws(self):
        import subprocess
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        done = subprocess.run([sys.executable, str(root / "scripts" / "brand.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_settings_default_on_and_can_be_switched_off(self):
        self.assertEqual(tray.hotkeys(SimpleNamespace(raw={})), {"tray": True, "hotkey": True})
        self.assertEqual(tray.hotkeys(SimpleNamespace(raw={"desktop": {"tray": False, "hotkey": False}})),
                         {"tray": False, "hotkey": False})
        self.assertEqual(tray.hotkeys(SimpleNamespace(raw={"desktop": "bad"})), {"tray": True, "hotkey": True})

    def test_a_shortcut_another_program_owns_falls_back_to_the_next_choice(self):
        taken = {0x20, ord("D"), ord("Y"), ord("U")}          # Ctrl+Alt+Space and every dictation choice are already in use elsewhere
        tried = []
        active = tray.claim(lambda ident, key: tried.append(key) or key not in taken)
        self.assertEqual(active, {tray.HOTKEY_OPEN: "Ctrl+Alt+J", tray.HOTKEY_STOP: "Ctrl+Alt+Backspace", tray.HOTKEY_TALK: "Ctrl+Alt+T",
                                  tray.HOTKEY_CHAT: "Ctrl+Alt+C"})
        self.assertNotIn(tray.HOTKEY_DICTATE, active, "with every choice taken the shortcut is simply left out")
        self.assertEqual(tray.claim(lambda ident, key: True)[tray.HOTKEY_TALK], "Ctrl+Alt+Space", "the usual shortcut is used when it is free")


if __name__ == "__main__":
    unittest.main()
