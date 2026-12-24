"""What is seen of JARVIS while its window is out of sight (jcc/glance.py, jcc/winctl.py in_view). No window, no screen."""
import re
import threading
import types
import unittest
from unittest import mock

from jcc import shell, winctl
from jcc.glance import ACTING, RESULT, Glance


class Popup:
    WORKS = True

    def __init__(self):
        self.up, self.did = True, []

    def shown(self):
        return self.up

    def hide(self, now=False):
        self.did.append(("hide", now))

    def through(self, on):
        self.did.append(("through", on))


class TestGlance(unittest.TestCase):
    def setUp(self):
        self.now, self.idle, self.sight, self.voice, self.marks = 1000.0, 1.0, False, False, True
        self.agent = types.SimpleNamespace(popup=Popup(), lock=threading.RLock(), turns={}, pending={}, main_in_sight=lambda: self.sight,
                                           voice_showing=lambda: self.voice, marks_on=lambda: self.marks)
        self.glance = Glance(self.agent, clock=lambda: self.now, idle=lambda: self.idle)
        patch = mock.patch("jcc.glance.time.sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def begin(self, rid="t1", **more):
        turn = types.SimpleNamespace(id=rid, chat=rid, started=self.now, stopping=False, compact=False, **more)
        self.agent.turns[rid] = turn
        return turn

    def end(self, turn, status="done"):
        self.agent.turns.pop(turn.id)
        return self.glance.finished(turn, status)

    def test_work_shows_only_while_the_app_cannot_be_seen(self):
        self.assertFalse(self.glance.wanted(), "nothing to say")
        self.begin()
        self.assertFalse(self.glance.wanted(), "an answer that comes at once never brings it up")
        self.now += 2
        self.assertTrue(self.glance.wanted())
        self.sight = True
        self.assertFalse(self.glance.wanted(), "never beside the window that shows the same")

    def test_an_older_kind_of_small_window_keeps_to_conversations(self):
        self.begin()
        self.now += 2
        self.agent.popup.WORKS = False
        self.assertFalse(self.glance.wanted())

    def test_shortening_a_chat_is_no_work_to_show(self):
        self.begin().compact = True
        self.now += 2
        self.assertEqual((self.glance.wanted(), self.glance.state()), (False, ""))

    def test_put_away_it_stays_away_until_there_is_a_question(self):
        self.begin()
        self.now += 2
        self.glance.wanted()
        self.glance.dismiss()
        self.assertFalse(self.glance.wanted())
        self.agent.pending["q"] = {}
        self.assertTrue(self.glance.wanted())
        self.assertEqual(self.glance.state(), "ask")

    def test_an_ending_is_told_once_here_or_by_a_notification(self):
        turn = self.begin()
        self.now += 2
        self.glance.wanted()
        self.assertTrue(self.end(turn))
        self.assertTrue(self.glance.wanted(), "it stays for a moment")
        self.now += RESULT["done"] + 0.1
        self.assertFalse(self.glance.wanted())

    def test_an_owner_who_is_away_gets_the_notification(self):
        for idle in (31.0, 600.0, None):
            turn = self.begin()
            self.now += 2
            self.glance.wanted()
            self.idle = idle
            self.assertFalse(self.end(turn))

    def test_what_jarvis_pressed_does_not_count_as_its_owner_being_there(self):
        turn = self.begin()
        self.now += 2
        self.glance.wanted()
        self.glance.acted()
        self.now += 10
        self.idle = 9.5
        self.assertFalse(self.end(turn))

    def test_never_shown_never_claimed(self):
        turn = self.begin()
        self.assertFalse(self.end(turn), "too quick to have been shown")
        turn = self.begin()
        self.now += 2
        self.glance.wanted()
        self.sight = True
        self.assertFalse(self.end(turn), "seen in the app")
        turn = self.begin()
        self.sight = False
        self.now += 2
        self.glance.wanted()
        self.assertFalse(self.end(turn, "cancelled"))

    def test_it_gets_out_of_the_way_of_what_jarvis_presses(self):
        self.begin()
        self.now += 2
        self.glance.wanted()
        self.glance.acted()
        self.assertEqual(self.agent.popup.did, [("hide", True)])
        self.assertFalse(self.glance.wanted(), "the line at the bottom of the screen says it meanwhile")
        self.now += ACTING + 0.1
        self.assertTrue(self.glance.wanted())

    def test_a_conversation_stays_up_and_presses_go_through_it(self):
        self.voice = True
        self.glance.acted()
        self.assertEqual(self.agent.popup.did, [("through", True)])
        self.assertTrue(self.glance.loose())

    def test_a_question_can_always_be_pressed(self):
        self.begin()
        self.now += 2
        self.glance.acted()
        self.agent.pending["q"] = {}
        self.assertTrue(self.glance.wanted())
        self.assertFalse(self.glance.loose())


class TestInView(unittest.TestCase):
    MAIN = re.compile("^JARVIS")

    def look(self, *rows):
        """Windows front to back, as a Mac lists them: (title, left, top, right, bottom)."""
        mac = types.SimpleNamespace(all=lambda: [{"handle": n, "title": row[0], "app": "x", "box": row[1:]} for n, row in enumerate(rows)])
        with mock.patch.object(winctl, "_mac", lambda: mac), mock.patch.dict("os.environ"):
            __import__("os").environ.pop("JCC_NO_WINDOW_FIND", None)
            return winctl.in_view(self.MAIN)

    def test_beside_covered_and_gone(self):
        jarvis = ("JARVIS", 0, 0, 1000, 800)
        self.assertTrue(self.look(jarvis, ("Browser", 0, 0, 1900, 1000)))
        self.assertTrue(self.look(("Browser", 500, 0, 1900, 1000), jarvis), "half of it can be seen")
        self.assertFalse(self.look(("Browser", 0, 0, 1900, 1000), jarvis))
        self.assertFalse(self.look(("Browser", 60, 0, 1900, 1000), jarvis), "a sliver is not in view")
        self.assertFalse(self.look(("Browser", 0, 0, 1900, 1000)), "minimised, or on another desktop")


class TestTheTaskbarButton(unittest.TestCase):
    def test_it_is_told_only_what_is_new(self):
        line = shell.Shell(types.SimpleNamespace(state_dir=None), 1, start=lambda: True)
        line.seen_at, line.state = line.clock(), {"main": {"open": True, "shown": False}}
        for doing in ("busy", "busy", "ask", "", ""):
            line.work(doing)
        self.assertEqual([order["state"] for _, _, order in line.orders], ["busy", "ask", ""])
        self.assertFalse(line.main_shown())
