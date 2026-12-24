"""Putting other apps' windows in their places (jcc/arrange.py). Stand-in windows only: none is really moved here."""
import unittest
from unittest import mock

from jcc import arrange, macdesk, quick, screens
from tests.helpers import as_windows
from tests.test_macdesk import FakeMac, OnAMac

MAIN = {"number": 1, "main": True, "left": 0, "top": 0, "width": 1920, "height": 1080, "work": (0, 0, 1920, 1040), "scale": 1.0}
SIDE = {"number": 2, "main": False, "left": 1920, "top": -330, "width": 2560, "height": 1600, "work": (1920, -330, 4480, 1270), "scale": 2.0}


class FakeUser32:
    """One window, with the invisible edge Windows gives it. `stubborn`: it keeps its size. `old`: an older app, which is
    sized for the wrong screen as soon as its edge reaches over one of another scaling."""

    def __init__(self, box=(100, 100, 700, 500), state="", stubborn=False, old=False, hangs=False):
        self.box, self.state, self.stubborn, self.old, self.hangs, self.lowered = box, state, stubborn, old, hangs, 0

    edge = property(lambda self: 14 if self.box[0] >= 1920 else 7)
    hung = lambda self, h: self.hangs                                    # noqa: E731
    sized = lambda self, h: not self.state                               # noqa: E731
    full = lambda self, h: self.state == "full"                          # noqa: E731

    def show(self, h, how):
        self.state = "full" if how == 3 else ""

    def drawn(self, h):
        screen = SIDE if (self.box[0] + self.box[2]) // 2 >= 1920 else MAIN
        return screen["work"] if self.state == "full" else self.box

    def outer(self, h):
        l, t, r, b = self.drawn(h)
        return l - self.edge, t, r + self.edge, b + self.edge

    def move(self, h, left, top, width, height):
        if self.stubborn:
            width, height = 500, 380
        elif self.old and left < 1920 < left + width:
            height *= 2
        edge = 14 if left >= 1920 else 7
        self.box = (left + edge, top, left + width - edge, top + height - edge)
        return True

    def lower(self, h):
        self.lowered += 1
        return True


class TestWords(unittest.TestCase):
    def test_places_are_understood_in_everyday_words(self):
        for said, place in (("on the left", "left"), ("the right half", "right"), ("full screen", "full"), ("maximised", "full"), ("behind the others", "behind"),
                            ("to the back", "behind"), ("left half of my screen", "left"), ("on the other screen", ""), ("", "")):
            self.assertEqual(arrange.place_in(said), place, said)

    def test_the_two_halves_fill_the_screen_and_leave_the_taskbar(self):
        left, right = arrange.box_for("left", {**MAIN, "work": (0, 0, 1921, 1040)}), arrange.box_for("right", {**MAIN, "work": (0, 0, 1921, 1040)})
        self.assertEqual((left[0], left[0] + left[2], right[0] + right[2], left[3]), (0, right[0], 1921, 1040))


@as_windows
class TestPutting(unittest.TestCase):
    def setUp(self):
        pass

    def put(self, api, place, screen=MAIN):
        with mock.patch.object(screens, "physical", mock.MagicMock()):
            return arrange.put(1, place, screen, api)

    def test_a_half_is_filled_to_its_edges(self):
        for state in ("", "full", "small"):
            api = FakeUser32(state=state)
            self.assertTrue(self.put(api, "right"), state)
            self.assertEqual(api.box, (960, 0, 1920, 1040), "the invisible edge is not left as a gap")

    def test_a_window_goes_to_a_screen_of_another_scaling(self):
        api = FakeUser32()
        self.assertTrue(self.put(api, "right", SIDE))
        self.assertEqual(api.box, (3200, -330, 4480, 1270))

    def test_an_older_app_beside_a_screen_of_another_scaling_is_not_left_twice_as_tall(self):
        api = FakeUser32(old=True)
        self.assertTrue(self.put(api, "right"))
        self.assertLess(api.box[3], 1080)

    def test_full_screen_is_reached_on_the_right_screen(self):
        api = FakeUser32()
        self.assertTrue(self.put(api, "full", SIDE))
        self.assertEqual((api.state, api.drawn(1)), ("full", SIDE["work"]))

    def test_behind_keeps_its_size_and_place(self):
        api = FakeUser32()
        self.assertTrue(self.put(api, "behind"))
        self.assertEqual((api.box, api.lowered), ((100, 100, 700, 500), 1))

    def test_a_window_that_will_not_go_or_does_not_answer_is_said_so(self):
        self.assertFalse(self.put(FakeUser32(stubborn=True), "left"))
        self.assertFalse(self.put(FakeUser32(hangs=True), "left"))
        self.assertFalse(self.put(FakeUser32(), "upside down"))


class TestOnAMac(OnAMac):
    def test_halves_and_behind(self):
        mac = FakeMac()
        found = screens.number(macdesk.raw_screens(mac))
        with mock.patch.object(macdesk, "window_box", side_effect=[(100, 100, 900, 700), (0, 25, 720, 900)]):
            self.assertTrue(macdesk.put(11, "left", found[0], mac))
        self.assertEqual(mac.placed, [(11, 0, 25, 720, 875)])
        raised = []
        mac.raise_window = raised.append
        self.assertTrue(macdesk.put(11, "behind", found[0], mac))
        self.assertEqual((raised, len(mac.placed)), ([12], 1), "the next window comes forward; this one is not moved")

    def test_a_window_that_stays_where_it_was_is_not_said_to_have_moved(self):
        mac = FakeMac()
        self.assertFalse(macdesk.put(11, "left", screens.number(macdesk.raw_screens(mac))[0], mac))


class Windows:
    def __init__(self, *rows):
        self.rows, self.focused = [{"handle": n, "title": title, "program": program} for n, (title, program) in enumerate(rows, 1)], []

    def all(self):
        return self.rows

    def app(self, handle):
        return self.rows[handle - 1]["program"]

    def focus(self, handle):
        self.focused.append(handle)


class TestFinding(unittest.TestCase):
    def setUp(self):
        self.win = Windows(("JARVIS Workspace", "chrome"), ("Discord - Google Chrome", "chrome"), ("Inbox - me - Outlook", "olk"), ("Song - Artist", "Spotify"), ("music", "explorer"))
        self.rows = arrange.listed(self.win)

    def test_an_app_is_not_its_website_and_never_jarvis(self):
        named = lambda name, **k: (arrange.app_window(name, self.rows, **k) or {}).get("handle")     # noqa: E731
        self.assertEqual((named("Outlook"), named("spotify"), named("Discord"), named("JARVIS Workspace")), (3, 4, None, None))
        self.assertEqual((named("Google Chrome"), named("Google Chrome", browsers=True)), (None, 2))
        self.assertEqual((arrange.site_window("discord.com", self.rows)["handle"], arrange.folder_window("music", self.rows)["handle"]), (2, 5))

    def test_the_window_named_is_placed_and_brought_into_sight(self):
        put = []
        with mock.patch.object(screens, "of_window", return_value=MAIN):
            self.assertEqual(arrange.place_named("spotify", "left", self.win, [MAIN], lambda *a: put.append(a) or True), ("Song - Artist", True))
            self.assertEqual(arrange.place_named("", "behind", self.win, [MAIN], lambda *a: put.append(a) or True)[0], "Discord - Google Chrome")
            self.assertIsNone(arrange.place_named("photoshop", "left", self.win, [MAIN], lambda *a: self.fail("nothing to move")))
        self.assertEqual([(h, place) for h, place, _ in put], [(4, "left"), (2, "behind")])
        self.assertEqual(self.win.focused, [4], "what goes behind is not brought forward")


from tests.test_quick_guards import QuickGuards as _Guards      # noqa: E402


class TestSaid(_Guards):
    def test_a_window_is_placed_with_no_ai(self):
        asked = []
        self.quick.act = lambda kind, value=None: asked.append((kind, value)) or ("Spotify", value[0] != "stuck")
        self.assertEqual(self.quick.handle("put spotify on the left half").say, "On the left.")
        self.assertEqual(self.quick.handle("make this full screen").say, "Full screen.")
        self.assertEqual(self.quick.handle("put that behind the others").say, "It’s behind the others.")
        self.assertEqual(asked, [("place", ("spotify", "left")), ("place", ("", "full")), ("place", ("", "behind"))])
        self.assertEqual(self.quick.handle("put stuck on the right").say, "Stuck would not go on the right.")
        self.quick.act = lambda kind, value=None: None
        self.assertEqual(self.quick.handle("put photoshop on the right").say, "I could not find a window called photoshop.")


del _Guards, OnAMac
