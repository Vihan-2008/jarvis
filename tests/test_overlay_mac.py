"""The marks on a Mac's screen (jcc/overlay.py), with the program that draws them stood in for: the real drawing thread
runs, and what it tells that program is looked at. Whether the real program shows it is checked on a real Mac by
scripts/mac_live_check.py."""
import json
import queue
import threading
import time
import unittest
from unittest import mock

from jcc import overlay, system


class Program:
    """Stands in for installer/mac/marks.swift behind a Popen."""

    def __init__(self, argv, **kw):
        self.argv, self.told, self.lines, self.open, self.up = argv, [], queue.Queue(), True, set()
        self.stdin, self.stdout = self, iter(self.lines.get, None)
        self.lines.put('{"still": false}\n')

    def write(self, line):
        if not self.open:
            raise OSError("closed")
        told = json.loads(line)
        self.told.append(told)
        if told["op"] == "put":
            self.up.add(told["id"])
        elif told["op"] in ("hide", "close"):
            self.up.discard(told["id"])
        elif told["op"] == "measure":
            self.lines.put(json.dumps({"n": told["n"], "w": len(told["text"]) * 7.0, "h": 16.0}) + "\n")
        elif told["op"] == "sync":
            self.lines.put(json.dumps({"n": told["n"]}) + "\n")

    def flush(self):
        pass

    def close(self):
        self.open = False
        self.lines.put(None)

    def wait(self, seconds=None):
        return 0

    def kill(self):
        self.close()


class Mac:
    def __init__(self):
        self.keys, self.buttons, self.at = set(), set(), (700.4, 500.2)

    def displays(self):
        return [{"handle": 1, "left": 0, "top": 0, "width": 1440, "height": 900, "main": True, "pixels": 2880, "builtin": True},
                {"handle": 2, "left": 1440, "top": 0, "width": 1920, "height": 1080, "main": False, "pixels": 1920, "builtin": False}]

    def pointer(self):
        return self.at

    def key_down(self, code):
        return code in self.keys

    def button_down(self, button):
        return button in self.buttons

    def front_pid(self):
        return 9

    def rows(self, every=False):
        return [{"handle": 1, "pid": 9, "app": "Notes", "name": "", "box": (1500, 100, 2300, 700)}]


def until(what, seconds=3.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.01)
    return False


class TestTheMarksOnAMac(unittest.TestCase):
    def setUp(self):
        self.mac, self.programs = Mac(), []

        def start(argv, **kw):
            self.programs.append(Program(argv, **kw))
            return self.programs[-1]
        for patch in (mock.patch.object(system, "PLATFORM", "darwin"), mock.patch.object(overlay, "helper", lambda: "/x/bin/jarvis-marks"),
                      mock.patch.object(overlay._Mac, "failed", 0), mock.patch.object(overlay, "_screen", lambda: overlay._Mac(start, self.mac))):
            patch.start()
            self.addCleanup(patch.stop)
        self.stopped = threading.Event()
        self.live = overlay.Live(on_stop=self.stopped.set, alive=lambda: True)
        self.addCleanup(self.live.close)

    def puts(self):
        return [t for t in self.programs[0].told if t["op"] == "put" and "shapes" in t] if self.programs else []

    def test_the_line_stands_on_the_screen_of_the_app_in_front(self):
        self.live.status("Typing")
        self.assertTrue(until(self.puts))
        line = self.puts()[0]
        self.assertEqual([s[1] for s in line["shapes"] if s[0] == "text"], ["JARVIS", "Typing", "Press Esc twice to stop"])
        self.assertTrue(1440 < line["x"] < 3360 - line["w"], "the second screen, where the window in front is")
        self.assertAlmostEqual(line["x"] + line["w"] / 2, 2400, delta=1)
        self.assertLess(line["y"] + line["h"], 1080 - 40, "above the Dock")

    def test_a_ring_and_its_note(self):
        self.live.point((300, 300, 160, 40), "Turn this on")
        self.assertTrue(until(lambda: len(self.puts()) >= 3))
        ring, *others = sorted(self.puts(), key=lambda t: abs(t["y"] + t["h"] / 2 - 320))
        self.assertEqual((ring["x"] + ring["w"] / 2, ring["y"] + ring["h"] / 2), (380, 320))
        self.assertTrue(any(["Turn this on"] == [s[1] for s in t["shapes"] if s[0] == "text"] for t in others))
        self.mac.at = (380, 320)
        self.mac.buttons = {0}
        self.assertTrue(until(lambda: not self.programs[0].up), "it goes when its owner clicks what it points at")

    def test_what_has_not_changed_is_not_said_again(self):
        self.live.status("Typing")
        self.assertTrue(until(self.puts))
        time.sleep(0.5)
        said = len(self.programs[0].told)
        time.sleep(0.3)
        self.assertLessEqual(len(self.programs[0].told) - said, 1)

    def test_everything_is_off_the_screen_while_a_picture_is_taken(self):
        self.live.status("Looking at the screen")
        self.assertTrue(until(lambda: self.programs and self.programs[0].up))
        with self.live.unseen():
            self.assertEqual(self.programs[0].up, set())
            self.assertEqual(self.programs[0].told[-1]["op"], "sync", "macOS has said that they are gone")
            time.sleep(0.1)
            self.assertEqual(self.programs[0].up, set())
        self.assertTrue(until(lambda: self.programs[0].up), "and back afterwards")

    def test_esc_twice_stops_jarvis(self):
        self.live.status("Typing")
        self.assertTrue(until(self.puts))
        for down in (True, False, True, False):
            self.mac.keys = {53} if down else set()
            time.sleep(0.12)
        self.assertTrue(self.stopped.wait(2))

    def test_the_program_ends_with_the_drawing(self):
        self.live.status("Typing")
        self.assertTrue(until(self.puts))
        self.live.close()
        self.assertTrue(until(lambda: not self.programs[0].open))

    def test_a_program_that_keeps_ending_is_left_alone(self):
        for tries in range(1, 4):
            self.live.status(f"Typing {tries}")
            self.assertTrue(until(lambda: len(self.programs) == tries))
            self.programs[-1].close()
            self.assertTrue(until(lambda: self.live.thread is None))
        self.live.status("Typing again")
        time.sleep(0.1)
        self.assertEqual(len(self.programs), 3)
        with mock.patch.object(system, "PLATFORM", "darwin"):
            self.assertFalse(overlay.can_draw())

    def test_whose_hand_is_on_the_mouse(self):
        from jcc import macax
        with mock.patch.object(macax, "mac", lambda: self.mac):
            self.assertEqual(overlay._pointer(), (700, 500))
            self.assertFalse(overlay._buttons_held())
            self.mac.buttons = {1}
            self.assertTrue(overlay.Hands().busy())


if __name__ == "__main__":
    unittest.main()
