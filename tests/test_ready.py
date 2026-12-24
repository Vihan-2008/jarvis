""""Get everything ready" (jcc/ready.py): the owner's own list, and opening what is on it one after another. Stand-in apps
and windows only: nothing is started and no window is moved."""
import json
import threading
from unittest import mock

from jcc import arrange, config, quick, ready, reminders, system
from tests.helpers import EngineTestCase, as_windows

SCREEN = {"number": 1, "main": True, "left": 0, "top": 0, "width": 1920, "height": 1080, "work": (0, 0, 1920, 1040)}
APPS = [{"Name": n, "AppID": n} for n in ("Discord", "Spotify", "Slack", "Notion", "Uninstall Slack")]
LIST22 = "37i9dQZF1DXcBWIGoYBM5M"


class Windows:
    def __init__(self, *titles):
        self.rows, self.focused = [], []
        for title in titles:
            self.open(title)

    def open(self, title):
        self.rows.append({"handle": len(self.rows) + 1, "title": title})

    def all(self):
        return [dict(r) for r in self.rows]

    def foreground(self):
        return self.rows[-1]["handle"] if self.rows else 0

    def focus(self, handle):
        self.focused.append(handle)


@as_windows
class ReadyCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.apps = quick.Apps(self.cfg, runner=lambda: json.dumps(APPS))
        self.apps.refresh(force=True)
        self.win, self.told, self.put, self.started, self.now = Windows(), [], [], [], 0.0

    def ready(self, start=None, put=None):
        def sleep(seconds):
            self.now += seconds
        return ready.Ready(self.cfg, self.apps, lambda what, **k: self.told.append(k), win=self.win, screens=lambda: [SCREEN], sleep=sleep, clock=lambda: self.now,
                           put=put or (lambda h, place, screen: self.put.append((h, place)) or True),
                           start=start or (lambda row: self.started.append(row["name"]) or self.win.open(row["name"])))

    def run_it(self, one):
        one.run("c")
        one.thread.join(5)
        self.assertFalse(one.busy())
        return [(line["name"], line["state"]) for line in one.now["items"]], [t["say"] for t in self.told if t.get("say")]


class TestTheList(ReadyCase):
    def test_there_is_none_to_begin_with_and_the_window_asks(self):
        self.assertEqual(ready.items(self.cfg), [])
        self.assertEqual(self.ready().run("c"), [])
        self.assertEqual(self.told, [{"chat": "c", "choose": True}])

    def test_things_are_added_by_name_and_each_gets_a_place(self):
        for words in ("discord", "Spotify", "example.com/news", f"https://open.spotify.com/playlist/{LIST22}?si=abc"):
            ready.add(self.cfg, self.apps, words)
        self.assertEqual([(r["kind"], r["name"], r["target"], r["place"]) for r in ready.items(self.cfg)],
                         [("app", "Discord", "", "left"), ("app", "Spotify", "", "right"), ("site", "example.com", "https://example.com/news", "behind"), ("playlist", "Spotify playlist", LIST22, "behind")])
        self.assertEqual(ready.add(self.cfg, self.apps, "discord", "full")["place"], "full", "said again with a place, it moves")
        with self.assertRaisesRegex(ready.ReadyError, "on the list already"):
            ready.add(self.cfg, self.apps, "discord")
        ready.remove(self.cfg, "discord")
        self.assertEqual(len(ready.items(self.cfg)), 3)
        with self.assertRaisesRegex(ready.ReadyError, "not on the list"):
            ready.remove(self.cfg, "discord")

    def test_an_app_that_is_not_there_is_said_so(self):
        with self.assertRaisesRegex(ready.ReadyError, "No app called Photoshop is installed"):
            ready.add(self.cfg, self.apps, "Photoshop")

    def test_nothing_unsafe_is_kept(self):
        for row in ({"kind": "site", "target": "javascript:alert(1)"}, {"kind": "site", "target": "file:///c:/x"}, {"kind": "site", "target": "https://me:pw@example.com"},
                    {"kind": "app", "name": "calc & del"}, {"kind": "app", "name": "C:\\evil.exe"}, {"kind": "project", "target": "no-such"}, {"kind": "playlist", "target": "x"},
                    {"kind": "command", "name": "x"}, {"kind": "app", "name": "Discord", "place": "ceiling"}, "text"):
            with self.assertRaises(ready.ReadyError, msg=str(row)):
                ready.save(self.cfg, [row])
        with self.assertRaisesRegex(ready.ReadyError, "holds 12"):
            ready.save(self.cfg, [{"name": f"App {n}"} for n in range(13)])
        self.assertEqual(ready.items(self.cfg), [])

    def test_a_damaged_file_or_line_does_not_lose_the_rest(self):
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (self.cfg.state_dir / "ready.json").write_text(json.dumps({"items": [{"kind": "project", "target": "gone"}, {"name": "Discord"}]}), "utf-8")
        self.assertEqual([r["name"] for r in ready.items(self.cfg)], ["Discord"])
        (self.cfg.state_dir / "ready.json").write_text("{", "utf-8")
        self.assertEqual(ready.items(self.cfg), [])

    def test_what_can_be_picked_leaves_out_uninstallers(self):
        self.win.open("Discord")
        got = self.ready().view()
        self.assertEqual((got["apps"], got["open"]), (["Discord", "Notion", "Slack", "Spotify"], ["Discord"]))


class TestOpening(ReadyCase):
    def setUp(self):
        super().setUp()
        ready.save(self.cfg, [{"name": "Discord", "place": "left"}, {"name": "Slack", "place": "right"}, {"name": "Notion", "place": "behind"}])

    def test_each_is_opened_placed_and_said_in_turn(self):
        states, said = self.run_it(self.ready())
        self.assertEqual(states, [("Discord", "up"), ("Slack", "up"), ("Notion", "up")])
        self.assertEqual(said, ["Discord, on the left.", "Slack, on the right.", "Notion, behind the others.", "Everything is ready."])
        self.assertEqual((self.put, self.win.focused), ([(1, "left"), (2, "right"), (3, "behind")], [1, 2]))

    def test_what_is_open_is_moved_and_not_opened_twice(self):
        self.win.open("Slack")
        states, _ = self.run_it(self.ready())
        self.assertEqual((states[1], self.started), (("Slack", "there"), ["Discord", "Notion"]))

    def test_one_that_fails_is_said_and_the_rest_carry_on(self):
        def start(row):
            if row["name"] == "Discord":
                return False
            if row["name"] == "Slack":
                raise OSError("secret path")
            self.win.open(row["name"])
        states, said = self.run_it(self.ready(start, put=lambda *a: False))
        self.assertEqual([s for _, s in states], ["missing", "failed", "loose"])
        self.assertEqual(said[-1], "Discord is not installed on this computer. Slack did not open. Notion is open, but it would not go behind the others.")

    def test_one_that_never_shows_a_window_does_not_hold_the_rest_up_for_ever(self):
        states, _ = self.run_it(self.ready(lambda row: None if row["name"] == "Discord" else self.win.open(row["name"])))
        self.assertEqual([s for _, s in states], ["failed", "up", "up"])
        self.assertLess(self.now, 25)

    def test_stop_opens_no_more(self):
        def start(row):
            self.win.open(row["name"])
            one.stop()
        one = self.ready(start)
        states, said = self.run_it(one)
        self.assertEqual(([s for _, s in states], said[-1]), (["up", "stopped", "stopped"], "Stopped."))
        self.assertFalse(one.stop(), "nothing is running any more")

    def test_asked_twice_it_runs_once(self):
        gate = threading.Event()
        one = self.ready(lambda row: gate.wait(5) and self.started.append(row["name"]) or self.win.open(row["name"]))
        one.run("c")
        first = one.thread
        one.run("c")
        gate.set()
        first.join(5)
        self.assertIs(one.thread, first)
        self.assertEqual(self.started, ["Discord", "Slack", "Notion"])


class TestWhereItCannot(EngineTestCase):
    def test_on_linux_it_says_so(self):
        cfg = config.load()
        one = ready.Ready(cfg, quick.Apps(cfg, runner=lambda: "[]"), lambda *a, **k: None, win=Windows())
        with mock.patch.object(system, "PLATFORM", "linux"):
            self.assertEqual((one.view()["can"], one.view()["why"]), (False, ready.NOT_HERE))
            for what in ("run", "show", "add"):
                with self.assertRaisesRegex(ready.ReadyError, "only available on Windows and macOS"):
                    one.do(what, "Discord")


class TestSaid(ReadyCase):
    def setUp(self):
        super().setUp()
        self.one = self.ready()
        self.quick = quick.Quick(self.cfg, self.apps, reminders.Reminders(self.cfg), lambda kind, value=None: self.one.do(*value) if kind == "ready" else None)
        self.quick.ready = self.one

    def test_the_list_is_run_and_changed_with_no_ai(self):
        self.assertIn("What should I open?", self.quick.handle("just get everything ready").say)
        self.assertEqual(self.quick.handle("add discord to that").say, "Added Discord, on the left.")
        self.assertEqual(self.quick.handle("add slack to my ready list, behind the others").say, "Added Slack, behind the others.")
        self.assertEqual(self.quick.handle("take discord off the list").say, "Took Discord out.")
        self.assertEqual(self.quick.handle("get everything ready").say, "Getting everything ready.")
        self.one.thread.join(5)

    def test_that_means_the_list_only_when_it_was_just_on_screen(self):
        self.assertIsNone(self.quick.handle("add discord to that"))
        self.assertEqual(ready.items(self.cfg), [])
        self.assertEqual(self.quick.handle("add discord to my ready list").say, "Added Discord, on the left.")


del ReadyCase
