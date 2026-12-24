"""The check that pulls JARVIS's window on a Mac (scripts/window_check.py), tried on made-up windows."""
import contextlib
import io
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import window_check  # noqa: E402

BAR = window_check.MENU_BAR


class FakeMac:
    """Two windows that follow the mouse, less what `lost` says of each pull, and never go above the menu bar."""

    def __init__(self, lost):
        self.tops, self.lost, self.count, self.held = {"JARVIS": BAR, "Calculator": 354}, lost, {"JARVIS": 0, "Calculator": 0}, None
        self.shown = False

    def rows(self):
        return [{"app": app, "pid": n, "box": (0 if app == "JARVIS" else 2000, top, 1000 if app == "JARVIS" else 2230, top + 600)}
                for n, (app, top) in enumerate(self.tops.items(), 1) if self.shown]

    def front_pid(self):
        return 1

    def _mouse(self, kind, x, y):
        app = "Calculator" if x >= 2000 else "JARVIS"
        if kind == 1:
            self.held = (app, y, self.tops[app])
        elif kind == 2 and self.held:
            app, start, top = self.held
            self.count[app] += 1
            way = y - start
            self.tops[app] = max(BAR, top + round(way * (1 - self.lost(app, self.count[app], way))))
            self.held = None


class TestPulls(unittest.TestCase):
    def verdict(self, lost):
        clock = [1000.0]

        def sleep(seconds):
            clock[0] += seconds
        mac = FakeMac(lost)
        nothing = mock.Mock(returncode=1)
        with mock.patch("jcc.macax.mac", return_value=mac), mock.patch.object(window_check.time, "sleep", sleep), \
                mock.patch.object(window_check.time, "time", lambda: clock[0]), mock.patch.object(window_check.subprocess, "run", return_value=nothing), \
                mock.patch.object(os, "getloadavg", return_value=(1.0, 1, 1), create=True), mock.patch.object(window_check.threading, "Thread"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            pulls = window_check.Pulls("made up")
            mac.shown = True
            pulls._measure()
            return pulls.finish(), out.getvalue()

    def test_a_window_that_follows_passes(self):
        good, said = self.verdict(lambda app, n, way: 0)
        self.assertTrue(good, said)
        self.assertIn("followed 20 of 20", said)

    def test_a_window_that_never_moves_fails(self):
        good, said = self.verdict(lambda app, n, way: 1 if app == "JARVIS" else 0)
        self.assertFalse(good, said)
        self.assertIn("followed 0 of", said)

    def test_one_that_does_not_go_back_up_fails(self):
        self.assertFalse(self.verdict(lambda app, n, way: 1 if app == "JARVIS" and way < 0 else 0)[0])

    def test_one_that_stops_short_again_and_again_fails(self):
        self.assertFalse(self.verdict(lambda app, n, way: 0.25 if app == "JARVIS" and n % 6 == 3 else 0)[0])

    def test_one_short_pull_down_is_not_counted_again_on_the_way_up(self):
        good, said = self.verdict(lambda app, n, way: 0.25 if app == "JARVIS" and n == 5 else 0)
        self.assertTrue(good, said)
        self.assertEqual(said.count(" after "), 1, said)
        self.assertIn("120 of 160", said)
        self.assertIn("Calculator, 20 pulls on this machine", said)


if __name__ == "__main__":
    unittest.main()
