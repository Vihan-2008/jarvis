"""What JARVIS shows on the screen while it works in other apps, and how its owner takes the screen back (jcc/overlay.py).

Nothing here draws on the real screen or looks at the real mouse: the parts that decide are tested as plain Python, and
the tools are given a stand-in screen that only writes down what it was told.
"""
import contextlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jcc import assistant, config, overlay, policy, system, voice_tools
from tests.helpers import EngineTestCase, as_windows
from tests.test_assistant_voice import FakeControls, FakeDesktop
from tests.test_gui import GuiTestCase


class TestEscTwice(unittest.TestCase):
    def press(self, esc, at):
        """One press and release of the key; True if it counted as the second of a pair."""
        fired = esc.feed(True, at)
        esc.feed(False, at + 0.05)
        return fired

    def test_two_presses_within_a_second_stop_and_slower_ones_do_not(self):
        esc = overlay.EscTwice()
        self.assertFalse(self.press(esc, 10.0))
        self.assertTrue(self.press(esc, 10.6))
        self.assertFalse(self.press(esc, 20.0), "a pair that fired is used up")
        self.assertFalse(self.press(esc, 21.5), "too slow: this is a first press again")
        self.assertTrue(self.press(esc, 22.0))

    def test_a_key_held_down_is_one_press(self):
        esc = overlay.EscTwice()
        self.assertFalse(any(esc.feed(True, 5.0 + step * 0.02) for step in range(40)))

    def test_an_esc_jarvis_presses_itself_is_not_the_owners(self):
        esc = overlay.EscTwice()
        self.press(esc, 1.0)                       # the owner pressed once...
        esc.own(1.2)                               # ...then JARVIS presses Esc as part of its work
        self.assertFalse(self.press(esc, 1.3))
        self.assertFalse(self.press(esc, 1.5), "and its own two in a row are not a stop either")
        self.assertFalse(self.press(esc, 3.0))
        self.assertTrue(self.press(esc, 3.4), "the owner's own pair still is")


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def pause(self, seconds):
        self.now += seconds


class TestHands(unittest.TestCase):
    def hands(self, moving_until=0.0, held_until=0.0):
        clock = Clock()

        def position():                            # the pointer travels while its owner moves it, then stays put
            return (int(min(clock.now, moving_until) * 1000), 0)

        return overlay.Hands(position, lambda: clock.now < held_until, clock, clock.pause), clock

    def test_a_still_mouse_is_free_at_once(self):
        hands, clock = self.hands()
        self.assertEqual(hands.wait(), "")
        self.assertLess(clock.now, 0.1)

    def test_it_waits_until_the_owner_lets_go(self):
        hands, clock = self.hands(moving_until=1.5)
        self.assertEqual(hands.wait(), "waited")
        self.assertGreater(clock.now, 1.5 + 0.4, "and a moment of stillness after that")
        hands, clock = self.hands(held_until=2.0)  # a button held down (a drag) counts the same
        self.assertEqual(hands.wait(), "waited")

    def test_an_owner_who_keeps_the_mouse_keeps_it(self):
        hands, clock = self.hands(moving_until=60.0)
        self.assertEqual(hands.wait(most=6.0), "busy")
        self.assertLess(clock.now, 7.0)

    def test_a_hand_resting_on_the_mouse_is_not_using_it(self):
        clock, spots = Clock(), iter([(100, 100), (101, 100)] * 4)
        self.assertEqual(overlay.Hands(lambda: next(spots), lambda: False, clock, clock.pause).wait(), "")


class TestWhereThingsGo(unittest.TestCase):
    AREA = (0, 0, 1920, 1040)

    def test_a_note_goes_under_its_ring_and_centred_on_it(self):
        self.assertEqual(overlay.note_place((500, 300, 100, 40), (160, 30), self.AREA, 6), (470, 346))

    def test_at_the_bottom_of_the_screen_it_goes_over_it(self):
        x, y = overlay.note_place((500, 1000, 100, 40), (160, 30), self.AREA, 6)
        self.assertEqual((x, y), (470, 964))

    def test_it_never_leaves_the_screen(self):
        for ring in ((0, 300, 40, 40), (1890, 300, 30, 30), (0, 0, 1920, 1040), (-50, -50, 30, 30), (900, 0, 60, 1040)):
            x, y = overlay.note_place(ring, (300, 34), self.AREA, 6)
            self.assertTrue(0 <= x and x + 300 <= 1920 and 0 <= y and y + 34 <= 1040, (ring, x, y))

    def test_beside_a_ring_as_tall_as_the_screen(self):
        x, y = overlay.note_place((900, 0, 60, 1040), (200, 34), self.AREA, 6)
        self.assertEqual(x, 966, "to its right, since neither under nor over it is on the screen")

    def test_a_second_screen_to_the_left_has_its_own_edges(self):
        x, y = overlay.note_place((-1900, 500, 40, 40), (300, 34), (-1920, 0, 0, 1080), 6)
        self.assertEqual((x, y), (-1920, 546))

    def test_a_note_keeps_off_another_mark_when_it_can(self):
        other = (440, 340, 200, 60)                # another ring, just under this one
        self.assertEqual(overlay.note_place((500, 300, 100, 40), (160, 30), self.AREA, 6, [other]), (470, 264), "over it instead")
        everywhere = [(0, 0, 1920, 1040)]
        self.assertEqual(overlay.note_place((500, 300, 100, 40), (160, 30), self.AREA, 6, everywhere), (470, 346), "no free place: the usual one")

    def test_the_ring_is_a_little_larger_than_the_control_and_never_tiny(self):
        self.assertEqual(overlay.ring_box((100, 100, 200, 40), 7, 30), (93, 93, 214, 54))
        left, top, wide, high = overlay.ring_box((100, 100, 4, 4), 7, 30)
        self.assertEqual((wide, high), (30, 30))
        self.assertEqual((left + wide / 2, top + high / 2), (102, 102), "still centred on it")

    def test_a_note_is_tied_to_its_ring_where_the_two_face_each_other(self):
        ring = (100, 100, 60, 40)
        self.assertEqual(overlay.stem_place(ring, (90, 148, 80, 30), 10), (130, 140, 0, 8))        # under it
        self.assertEqual(overlay.stem_place(ring, (90, 62, 80, 30), 10), (130, 92, 0, 8))          # over it
        self.assertEqual(overlay.stem_place(ring, (168, 105, 80, 30), 10), (160, 120, 8, 0))       # to its right
        self.assertEqual(overlay.stem_place(ring, (12, 105, 80, 30), 10), (92, 120, 8, 0))         # to its left
        self.assertEqual(overlay.stem_place(ring, (120, 148, 200, 30), 10), (140, 140, 0, 8))      # pushed aside by the screen's edge
        self.assertIsNone(overlay.stem_place(ring, (155, 148, 80, 30), 10), "They hardly overlap: no line, not a crooked one.")
        self.assertIsNone(overlay.stem_place(ring, (110, 110, 80, 30), 10), "The note lies on the ring.")

    def test_the_line_steps_aside_for_a_click_and_comes_back_later(self):
        low, high, berth = (500, 1000, 400, 40), (500, 26, 400, 40), overlay.Berth()
        self.assertFalse(berth.choose(low, high, 24, [], 10.0, tap=(700, 500)))
        self.assertTrue(berth.choose(low, high, 24, [], 11.0, tap=(700, 980)), "A click 20 away from it is in its way.")
        self.assertTrue(berth.choose(low, high, 24, [], 12.0, told=True), "Too soon: JARVIS may click there again.")
        self.assertTrue(berth.choose(low, high, 24, [], 13.5), "It comes back with the next step, not by itself.")
        self.assertFalse(berth.choose(low, high, 24, [], 13.5, told=True))

    def test_the_line_keeps_off_a_mark_for_as_long_as_it_shows(self):
        low, high, mark, berth = (500, 1000, 400, 40), (500, 26, 400, 40), (600, 1010, 50, 20), overlay.Berth()
        self.assertTrue(berth.choose(low, high, 24, [mark], 10.0))
        self.assertTrue(berth.choose(low, high, 24, [mark], 30.0, told=True))
        self.assertFalse(berth.choose(low, high, 24, [], 32.5, told=True))
        crowded = overlay.Berth()
        self.assertFalse(crowded.choose(low, high, 24, [mark, (600, 30, 50, 20)], 10.0), "Nowhere better to go: it stays.")

    def test_the_line_fades_from_one_place_to_the_other(self):
        self.assertEqual(overlay.crossing(0.0), (False, 1.0))
        self.assertEqual(overlay.crossing(0.12), (True, 0.0))
        self.assertEqual(overlay.crossing(0.5), (True, 1.0))

    def test_with_windows_animations_off_a_click_is_a_still_ring(self):
        self.assertEqual([overlay.still_tap(0), overlay.still_tap(0.34)], [1.0, 1.0])
        self.assertTrue(0 < overlay.still_tap(0.45) < 1)
        self.assertEqual(overlay.still_tap(0.56), 0.0)
        self.assertGreaterEqual(overlay.TAP_SECONDS, 0.55, "The ring is not taken away before it has faded.")

    def test_the_ring_of_a_click_opens_and_fades(self):
        self.assertEqual(overlay.ripple(0), (0, 1))
        self.assertEqual(overlay.ripple(1), (1, 0))
        opened, strength = overlay.ripple(0.3)
        self.assertGreater(opened, 0.5, "most of the opening happens early, where the eye is")
        self.assertEqual(strength, 1, "and it stays strong long enough to be found")
        self.assertTrue(0 < overlay.ripple(0.7)[1] < 1)
        self.assertEqual(overlay.ripple(7), (1, 0))

    def test_long_words_are_cut_with_a_mark(self):
        self.assertEqual(overlay.short("  Pressing   Save "), "Pressing Save")
        cut = overlay.short("x" * 200)
        self.assertEqual((len(cut), cut[-1]), (60, "…"))

    def test_where_nothing_can_draw_nothing_is_started(self):
        with mock.patch.object(overlay.os, "name", "posix"):
            live = overlay.Live()
            live.status("Typing")
            live.tap(1, 2)
            live.point((1, 2, 3, 4), "Here")
            with live.unseen():
                pass
            live.close()
            self.assertIsNone(live.thread)


class Seen(overlay.Screen):
    """A screen that only writes down what it was told."""

    live = True

    def __init__(self):
        self.told, self.hidden = [], False

    def status(self, text, at=None):
        self.told.append(("status", text))

    def tap(self, x, y):
        self.told.append(("tap", x, y))

    def point(self, box, note=""):
        self.told.append(("point", tuple(box), note))

    def clear(self):
        self.told.append(("clear",))

    def own_keys(self):
        self.told.append(("own",))

    @contextlib.contextmanager
    def unseen(self):
        self.hidden = True
        try:
            yield
        finally:
            self.hidden = False

    def of(self, kind):
        return [row for row in self.told if row[0] == kind]


class Hand:
    def __init__(self, state=""):
        self.state, self.asked = state, 0

    def wait(self):
        self.asked += 1
        return self.state


@as_windows
class TestTheToolsShowTheirWork(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="jcc-overlay-"))
        self.level, self.asked, self.window = "sending", [], None
        self.desktop, self.controls, self.screen = FakeDesktop(), FakeControls(), Seen()
        for item in self.controls.items:
            item.update(w=120, h=40)

        def service(op, payload):
            if op == "turn":
                return {"turn": "t1"}
            ctx = policy.Context(window=payload["window"], control=payload["control"], state_dir=str(self.tmp), level=self.level)
            decision = policy.decide(payload["tool"], payload["args"], ctx)
            if decision.verdict == policy.DENY:
                return {"ok": False, "reason": decision.reason}
            if policy.needs_owner(decision, ctx):
                self.asked.append(decision.question)
                return {"ok": False}
            return {"ok": True}

        self.box = voice_tools.Toolbox(self.desktop, service, lambda *a: (0, ""), self.controls, lambda: 77)
        self.box.state_dir, self.box.screen = self.tmp, self.screen
        patch = mock.patch.object(voice_tools.time, "sleep", lambda seconds: None)
        patch.start()
        self.addCleanup(patch.stop)
        import shutil
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def call(self, tool, **args):
        reply = voice_tools.handle(self.box, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})
        return reply["result"]

    def text(self, tool, **args):
        return self.call(tool, **args)["content"][0]["text"]

    # ------------------------------------------------------------------ "show me"
    def test_pointing_at_a_control_draws_a_ring_round_it_and_presses_nothing(self):
        said = self.text("point_at", name="send", note="Press this when you are ready")
        self.assertEqual(self.screen.of("point"), [("point", (240, 380, 120, 40), "Press this when you are ready")])   # (Send is at 300, 400)
        self.assertEqual(self.desktop.done, [])
        self.assertFalse([c for c in self.controls.calls if c["op"] in ("press", "set")])
        self.assertIn('round "Send"', said)
        self.assertIn("Nothing was pressed", said)
        self.assertEqual(self.asked, [], "pointing is never asked about")

    def test_pointing_at_a_spot_of_the_picture(self):
        self.text("point_at", x=100, y=50)         # (the stand-in desktop shows the screen at half size)
        (_, box, note), = self.screen.of("point")
        self.assertEqual((box[0] + box[2] // 2, box[1] + box[3] // 2, note), (200, 100, ""))

    def test_pointing_needs_something_to_point_at(self):
        self.assertTrue(self.call("point_at")["isError"])
        self.assertTrue(self.call("point_at", name="no such thing")["isError"])
        self.assertEqual(self.screen.of("point"), [])

    def test_a_private_window_is_not_pointed_into(self):
        self.box.win = voice_tools._OneWindow(type("D", (), {"window_title": lambda s: "Sign in - HDFC NetBanking"})(), lambda: 77)
        reply = self.call("point_at", name="send")
        self.assertTrue(reply["isError"])
        self.assertEqual(self.screen.of("point"), [])

    def test_even_when_every_step_is_asked_about_pointing_is_not(self):
        self.level = "all"
        self.assertNotIn("isError", self.call("point_at", name="bold"))
        self.assertEqual(self.asked, [])

    def test_the_marks_can_be_taken_away(self):
        self.assertIn("off the screen", voice_tools.handle(self.box, {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "more", "arguments": {"tool": "clear_marks", "arguments": {}}}})["result"]["content"][0]["text"])
        self.assertEqual(self.screen.of("clear"), [("clear",)])

    def test_a_secret_in_a_note_is_not_put_on_the_screen(self):
        self.text("point_at", name="send", note="use sk-ant-api03-" + "a" * 40)
        self.assertNotIn("sk-ant-api03", self.screen.of("point")[0][2])

    # ------------------------------------------------------------------ what is shown while it works
    def test_a_click_is_shown_where_it_lands_and_named(self):
        self.controls.under = {"n": "Send"}
        self.level = "bypass"
        self.text("click", x=150, y=200)
        self.assertEqual(self.screen.of("tap"), [("tap", 300, 400)])
        self.assertEqual(self.screen.of("status"), [("status", "Clicking Send")])

    def test_a_button_pressed_without_the_pointer_is_shown_too(self):
        self.text("click_control", name="bold")
        self.assertEqual(self.screen.of("tap"), [("tap", 80, 60)])
        self.assertEqual(self.screen.of("status"), [("status", "Pressing “Bold”")])
        self.assertEqual(self.desktop.done, [])

    def test_what_is_typed_is_never_shown(self):
        self.text("type_text", text="my private thoughts")
        self.text("type_into", text="more private words", name="to")
        self.assertEqual({row[1] for row in self.screen.of("status")}, {"Typing"})

    def test_its_own_key_presses_are_announced_so_esc_is_not_a_stop(self):
        self.text("press_keys", keys="esc")
        self.assertEqual([row[0] for row in self.screen.told], ["status", "own"])
        self.assertEqual(self.screen.of("status"), [("status", "Pressing esc")])

    def test_a_refused_step_is_not_announced(self):
        self.box.win = voice_tools._OneWindow(type("D", (), {"window_title": lambda s: "Sign in - HDFC NetBanking"})(), lambda: 77)
        self.assertTrue(self.call("type_text", text="hello")["isError"])
        self.assertEqual(self.screen.told, [])

    def test_the_picture_of_the_screen_is_taken_without_the_marks(self):
        hidden = []
        self.desktop.capture = lambda: (hidden.append(self.screen.hidden), (4, 2, b"\x89PNG-fake"))[1]
        self.call("see_screen")
        self.assertEqual(hidden, [True])
        self.assertFalse(self.screen.hidden)

    # ------------------------------------------------------------------ the owner's hand comes first
    def test_with_the_mouse_in_use_nothing_is_clicked_typed_or_pressed(self):
        self.box.hands = Hand("busy")
        for tool, args in (("click", {"x": 10, "y": 10}), ("type_text", {"text": "hello"}), ("press_keys", {"keys": "enter"}), ("scroll", {"amount": -3})):
            reply = self.call(tool, **args)
            self.assertTrue(reply["isError"], tool)
            self.assertIn("using the mouse", reply["content"][0]["text"])
        self.assertEqual(self.desktop.done, [])

    def test_after_waiting_for_the_mouse_the_report_says_so(self):
        self.box.hands = Hand("waited")
        self.assertIn("waited until the user let go", self.text("click", x=10, y=10))
        self.assertEqual(len(self.desktop.done), 1)

    def test_what_came_to_that_spot_while_waiting_is_not_clicked(self):
        self.box.hands = Hand("waited")
        spots = iter([77, 99])                     # the window being worked in; then, after the wait, some other window
        self.box.win.at = lambda x, y: next(spots)
        reply = self.call("click", x=10, y=10)
        self.assertTrue(reply["isError"])
        self.assertIn("another window came", reply["content"][0]["text"])
        self.assertEqual(self.desktop.done, [])

    def test_a_free_mouse_changes_nothing(self):
        self.box.hands = Hand("")
        self.assertNotIn("waited", self.text("click", x=10, y=10))
        self.assertEqual(self.box.hands.asked, 1)

    def test_tools_that_need_no_pointer_do_not_wait_for_it(self):
        self.box.hands = Hand("busy")
        self.assertNotIn("isError", self.call("click_control", name="bold"))      # pressed through Windows itself
        self.assertNotIn("isError", self.call("type_into", text="hi", name="to"))  # the box is filled directly
        self.assertNotIn("isError", self.call("list_controls"))
        self.assertNotIn("isError", self.call("point_at", name="send"))

    # ------------------------------------------------------------------ speed
    def test_speed_is_the_owners_choice_and_a_change_counts_at_once(self):
        self.desktop.glide, self.desktop.key_gap = 0.0, 0.004
        self.text("click", x=10, y=10)
        self.assertEqual((self.desktop.glide, self.desktop.key_gap), (0.22, 0.004), "balanced, unless they chose")
        (self.tmp / "assistant.json").write_text(json.dumps({"pace": "follow"}), "utf-8")
        self.text("click", x=10, y=10)
        self.assertEqual((self.desktop.glide, self.desktop.key_gap), (0.55, 0.018))
        (self.tmp / "assistant.json").write_text(json.dumps({"pace": "fast", "marks": False, "live": False}), "utf-8")
        self.text("click", x=10, y=10)
        self.assertEqual(self.desktop.glide, 0.0)
        self.assertEqual(self.box.prefs(), {"pace": "fast", "marks": False, "live": False})

    def test_settings_that_cannot_be_read_mean_the_usual(self):
        (self.tmp / "assistant.json").write_text("{not json", "utf-8")
        self.assertEqual(self.box.prefs(), {"pace": "balanced", "marks": True, "live": False})
        (self.tmp / "assistant.json").unlink()
        self.assertEqual(self.box.prefs(), {"pace": "balanced", "marks": True, "live": False})

    def test_a_desktop_without_speeds_is_left_as_it_is(self):
        self.text("click", x=10, y=10)
        self.assertFalse(hasattr(self.desktop, "glide"))

    def test_by_itself_a_toolbox_draws_nothing_and_waits_for_nothing(self):
        box = voice_tools.Toolbox(FakeDesktop(), lambda op, payload: {"ok": True}, None, FakeControls(), lambda: 77)
        self.assertIs(type(box.screen), overlay.Screen)
        self.assertFalse(box.screen.live)
        self.assertIsNone(box.hands)


class TestWhereTheToolsAreOffered(unittest.TestCase):
    def names(self, platform):
        with mock.patch.object(system, "PLATFORM", platform):
            return {tool["name"] for tool in voice_tools.offered(full=True)}, {tool["name"] for tool in voice_tools.offered()}

    def test_on_windows_pointing_is_an_everyday_tool(self):
        every, sent = self.names("win32")
        self.assertTrue({"point_at", "clear_marks"} <= every)
        self.assertIn("point_at", sent)
        self.assertNotIn("clear_marks", sent, "the rare one is reached through more")

    def test_on_a_mac_it_is_offered_when_the_program_that_draws_is_there(self):
        with mock.patch.object(overlay, "helper", lambda: "/x/bin/jarvis-marks"):
            every, sent = self.names("darwin")
            self.assertTrue({"point_at", "clear_marks"} <= every)
            self.assertIn("point_at", sent)
            with mock.patch.object(system, "PLATFORM", "darwin"):
                self.assertIn("point_at", assistant.for_this_system(assistant.SYSTEM))
        with mock.patch.object(overlay, "helper", lambda: None):
            self.assertFalse({"point_at", "clear_marks"} & self.names("darwin")[0])
            with mock.patch.object(system, "PLATFORM", "darwin"):
                self.assertIn("not installed", voice_tools.missing("point_at"))
                self.assertNotIn("point_at", assistant.for_this_system(assistant.SYSTEM))

    def test_on_linux_it_is_not_offered_and_says_why(self):
        self.assertFalse({"point_at", "clear_marks"} & self.names("linux")[0])
        with mock.patch.object(system, "PLATFORM", "linux"):
            self.assertIn("only available on Windows and macOS", voice_tools.missing("point_at"))
            self.assertNotIn("point_at", assistant.for_this_system(assistant.SYSTEM))
        with mock.patch.object(system, "PLATFORM", "win32"):
            self.assertIn("point_at", assistant.for_this_system(assistant.SYSTEM))

    def test_every_tool_that_is_announced_exists(self):
        self.assertTrue(set(voice_tools.DOING) <= voice_tools.NAMES)
        self.assertTrue({"point_at", "clear_marks"} <= set(assistant.STEP_WORDS))


class TestTheOwnersChoices(EngineTestCase):
    def test_showing_and_speed_are_settings_with_sensible_usual_values(self):
        cfg = config.load()
        self.assertEqual((assistant.settings(cfg)["marks"], assistant.settings(cfg)["pace"]), (True, "balanced"))
        self.assertEqual(assistant.configure(cfg, {"marks": False, "pace": "follow"})["pace"], "follow")
        saved = json.loads((cfg.state_dir / "assistant.json").read_text("utf-8"))
        self.assertEqual((saved["marks"], saved["pace"]), (False, "follow"), "where the tools read them")
        for bad in ({"pace": "warp"}, {"pace": True}, {"marks": "yes"}):
            with self.assertRaises(ValueError):
                assistant.configure(cfg, bad)


class TestWhereTheLiveSignGoes(unittest.TestCase):
    AREA = (0, 0, 1920, 1080)

    def test_top_centre_unless_jarvis_own_window_is_under_it(self):
        from jcc import overlay
        self.assertEqual(overlay.eye_place(self.AREA, 320, 32, 1.0), (800, 10))
        self.assertEqual(overlay.eye_place(self.AREA, 320, 32, 1.0, [(200, 300, 1500, 900)]), (800, 10), "a window lower down is not covered")
        self.assertEqual(overlay.eye_place(self.AREA, 320, 32, 1.0, [(0, 300, 600, 900), (1300, 0, 1900, 700)]), (800, 10), "nor one to the side")
        x, y = overlay.eye_place(self.AREA, 320, 32, 1.0, [(300, 0, 1500, 800)])
        self.assertEqual(x, 800)
        self.assertGreater(y, 900, "JARVIS at the top of the screen: its Files and Settings buttons stay clear, the sign is at the bottom")
        self.assertLess(y + 32, 1080 - 40, "and above the taskbar")
        self.assertEqual(overlay.eye_place((1920, 0, 3840, 1080), 320, 32, 1.0, [(300, 0, 1500, 800)]), (2720, 10), "a window on the other screen does not matter")


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(os.name == "nt", "the Windows pointer")
class TestThePointerGlides(unittest.TestCase):
    """The pointer is moved by a stand-in for Windows: the real one stays where it is."""

    class User32:
        def __init__(self, x, y):
            self.at, self.moves = (x, y), []

        def GetCursorPos(self, pointer):
            pointer._obj.x, pointer._obj.y = self.at

        def SetCursorPos(self, x, y):
            self.at = (x, y)
            self.moves.append((x, y))

    def desktop(self, glide):
        from jcc import computer
        desktop = computer.Desktop.__new__(computer.Desktop)
        desktop.user32, desktop.glide = self.User32(100, 100), glide
        return desktop

    def test_it_travels_there_quickly_at_first_and_ends_exactly_on_the_spot(self):
        from jcc import computer
        desktop = self.desktop(0.22)
        with mock.patch.object(computer.time, "sleep", lambda seconds: None):
            desktop._glide(1300, 700)
        moves = desktop.user32.moves
        self.assertEqual(moves[-1], (1300, 700))
        self.assertGreater(len(moves), 10)
        self.assertEqual(moves, sorted(moves), "always towards it, never back")
        first, last = moves[1][0] - moves[0][0], moves[-1][0] - moves[-2][0]
        self.assertGreater(first, last, "fast at first, then settling")

    def test_a_short_hop_takes_fewer_steps_than_a_long_move(self):
        from jcc import computer
        near, far = self.desktop(0.55), self.desktop(0.55)
        with mock.patch.object(computer.time, "sleep", lambda seconds: None):
            near._glide(130, 100)
            far._glide(1800, 900)
        self.assertLess(len(near.user32.moves), len(far.user32.moves) / 2)


class TestEscTwiceStopsTheRequest(GuiTestCase):
    """What the app does when the tools tell it Esc was pressed twice."""

    def test_only_the_request_those_tools_are_working_on_is_stopped(self):
        helper = self.state.assistant
        mine, other = assistant.Turn("t1", "chat-a", "haiku", False, None), assistant.Turn("t2", "chat-b", "haiku", False, None)
        helper.turns.update({"chat-a": mine, "chat-b": other})
        helper.session_chat["s1"] = "chat-a"
        self.assertEqual(self.state.voice_tool({"op": "stop", "session": "s1"}), {"stopped": True})
        self.assertTrue(mine.stopping)
        self.assertFalse(other.stopping, "another chat's work carries on")
        self.assertFalse((self.state.cfg.state_dir / "computer-stop").exists(), "nor is everything else held up")
        self.assertEqual(self.state.voice_tool({"op": "stop", "session": "nobody"}), {"stopped": False})


class TestSaidOverItsOwnVoice(GuiTestCase):
    def test_a_lone_word_that_can_only_have_been_stop_stops_it(self):
        """0.1.53: "Stop", said while JARVIS read an email aloud, was written "STAWG." and dropped, and it read on."""
        agent = self.state.assistant
        for heard in ("STAWG.", "Stop", "stap", "Stopp!", "stahp"):
            self.assertEqual(agent.weigh(heard, doing="speaking")["verdict"], "stop", heard)
        for heard in ("Stay there for a second", "start the car", "story", "stand up", "what is a stag"):
            self.assertNotEqual(agent.weigh(heard, doing="speaking")["verdict"], "stop", heard)
        self.assertNotEqual(agent.weigh("STAWG.", doing="working")["verdict"], "stop", "only over its voice: work is not stopped on a guess")
