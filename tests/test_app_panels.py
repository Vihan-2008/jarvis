"""Other apps as panels in Talk (jcc/apppanels.py) and what holds their windows (jcc/appkeep.py): what is decided, with
stand-ins for the windows, the apps and the keeper. No window is opened, moved or looked at here."""
import json
import os
import queue
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from jcc import appkeep, apppanels, assistant, config, liveview, phone, phone_link, policy, quick, reminders, voice_tools
from jcc.chats import Chats
from tests.helpers import EngineTestCase
from tests.test_assistant_voice import AssistantCase


class Keeper:
    """The keeper's program: what it was told, and a way to answer for it."""
    def __init__(self):
        self.lines, self.told, self.over = queue.Queue(), [], False
        self.stdin, self.stdout = self, iter(self.lines.get, None)

    def write(self, line):
        if self.over:
            raise OSError("ended")
        self.told.append(json.loads(line))

    def flush(self):
        pass

    def close(self):
        self.over = True

    def poll(self):
        return 1 if self.over else None

    def says(self, **news):
        self.lines.put(json.dumps(news))

    def dies(self):
        self.over = True
        self.lines.put(None)


class Windows:
    def __init__(self, *rows):
        self.rows = [dict(zip(("handle", "title", "program"), row)) for row in rows]

    def all(self):
        return [dict(row) for row in self.rows]

    def app(self, handle):
        return next(row["program"] for row in self.rows if row["handle"] == handle)


def until(test, most=5.0):
    end = time.time() + most
    while time.time() < end:
        if test():
            return True
        time.sleep(0.01)
    return False


class PanelCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.apps = quick.Apps(self.cfg, runner=lambda: "[]")
        self.apps._keep({n.lower(): n + "!id" for n in ("Spotify", "Google Chrome", "Sketch Book")}, {n.lower(): n for n in ("Spotify", "Google Chrome", "Sketch Book")})
        self.said, self.did, self.keepers, self.windows, self.host = [], [], [], Windows((1, "JARVIS · Workspace", "JARVIS")), 77
        for name, value in (("OPENING", 1.0), ("ASKED", 0.6), ("AFTER", 0.8), ("ENDED", 0.3)):
            patch = mock.patch.object(apppanels, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        kind = mock.patch.object(apppanels.system, "kind", lambda: "windows")
        kind.start()
        self.addCleanup(kind.stop)
        self.panels = apppanels.AppPanels(self.cfg, lambda k, **more: self.said.append(more), self.apps, self.act, lambda: self.host, keeper=self.keeper, windows=self.windows)
        self.panels._bring_up = lambda window: self.did.append(("up", window))
        self.addCleanup(lambda: [one.dies() for one in self.keepers])

    def keeper(self):
        self.keepers.append(Keeper())
        return self.keepers[-1]

    def act(self, kind, value=None):
        self.did.append((kind, value))

    def appear(self, handle=5, title="Spotify Premium", program="Spotify"):
        self.windows.rows.append({"handle": handle, "title": title, "program": program})

    def told(self, do):
        return [one for keeper in self.keepers for one in keeper.told if one["do"] == do]

    def hold(self, name="spotify", ident="a"):
        """Up to the moment the keeper has it."""
        self.panels.told({"do": "want", "id": ident, "app": name})
        self.panels.told({"do": "frame", "id": ident, "frame": [10, 20, 600, 400], "show": True, "n": 1})
        self.assertTrue(until(lambda: self.told("hold")), self.said)
        self.keepers[-1].says(e="held", id=ident)
        self.assertTrue(until(lambda: {"do": "held", "id": ident} in self.said))


class TestHolding(PanelCase):
    def test_an_open_app_is_taken_and_not_started_again(self):
        self.appear()
        self.hold()
        self.assertEqual(self.did, [], "nothing was started")
        self.assertEqual(self.told("hold")[0], {"do": "hold", "id": "a", "window": 5, "host": 77, "frame": [10, 20, 600, 400], "show": True})

    def test_one_that_is_not_open_is_started_and_its_window_waited_for(self):
        self.panels.told({"do": "want", "id": "a", "app": "spotify"})
        self.panels.told({"do": "frame", "id": "a", "frame": [0, 0, 600, 400], "show": True, "n": 1})
        self.assertTrue(until(lambda: self.did == [("app", "Spotify!id")]))
        self.assertEqual(self.told("hold"), [])
        self.appear()
        self.assertTrue(until(lambda: self.told("hold")))

    def test_a_web_page_of_that_name_and_jarvis_itself_are_never_taken(self):
        self.windows.rows += [{"handle": 6, "title": "Spotify - Web Player - Google Chrome", "program": "chrome"}, {"handle": 7, "title": "JARVIS · Spotify", "program": "JARVIS"}]
        self.panels.told({"do": "want", "id": "a", "app": "spotify"})
        self.assertTrue(until(lambda: any(one["do"] == "gone" for one in self.said)))
        self.assertEqual(self.told("hold"), [])

    def test_no_window_in_time_is_said_in_one_sentence(self):
        self.panels.told({"do": "want", "id": "a", "app": "spotify"})
        self.assertTrue(until(lambda: any("could not find the window of Spotify in time" in one.get("text", "") for one in self.said)))
        self.assertEqual(self.panels.live(), [])

    def test_an_older_place_that_comes_late_is_not_used(self):
        self.appear()
        self.hold()
        for n, x in ((3, 30), (2, 20)):
            self.panels.told({"do": "frame", "id": "a", "frame": [x, 0, 500, 300], "show": True, "n": n})
        self.assertEqual([one["frame"][0] for one in self.told("frame")], [30])

    def test_only_whole_sensible_places_are_passed_on(self):
        self.appear()
        self.hold()
        for frame in ([1, 2, 3], [0, 0, 0, 10], [0, 0, "9", 9], [0, 0, 1e9, 9], None, [0, 0, True, 5]):
            with self.assertRaises(ValueError, msg=str(frame)):
                self.panels.told({"do": "frame", "id": "a", "frame": frame, "show": True, "n": 9})

    def test_administrator_apps_and_apps_too_large_open_by_themselves_with_the_reason(self):
        self.appear()
        self.hold()
        self.keepers[-1].says(e="no", id="a", why="admin")
        self.assertTrue(until(lambda: ("up", 5) in self.did))
        self.assertIn("runs as administrator", self.said[-1]["text"])
        self.said.clear()
        self.keepers[-1].told.clear()
        self.hold(ident="b")
        self.panels.told({"do": "give", "id": "b", "how": "front", "why": "size"})
        self.assertEqual(self.told("give"), [{"do": "give", "id": "b", "how": "front"}])
        self.keepers[-1].says(e="gone", id="b", why="given", back=True)
        self.assertTrue(until(lambda: "small enough" in self.said[-1].get("text", "")))

    def test_put_away_says_nothing_and_does_not_bring_it_up(self):
        self.appear()
        self.hold()
        self.panels.told({"do": "give", "id": "a", "how": "behind"})
        self.keepers[-1].says(e="gone", id="a", why="given", back=True)
        self.assertTrue(until(lambda: self.said[-1] == {"do": "gone", "id": "a", "text": ""}))
        self.assertEqual(self.did, [])

    def test_an_opening_picture_that_closes_makes_room_for_the_real_window(self):
        self.panels.told({"do": "want", "id": "a", "app": "spotify"})
        self.panels.told({"do": "frame", "id": "a", "frame": [0, 0, 600, 400], "show": True, "n": 1})
        until(lambda: self.did)
        self.appear(5)
        self.assertTrue(until(lambda: len(self.told("hold")) == 1))
        self.windows.rows.pop()
        with mock.patch.object(self.panels, "_running_still", lambda row: True):
            self.keepers[-1].says(e="gone", id="a", why="closed")
            time.sleep(0.1)
            self.appear(8)
            self.assertTrue(until(lambda: len(self.told("hold")) == 2))
        self.assertEqual(self.told("hold")[1]["window"], 8)
        self.assertEqual(self.did, [("app", "Spotify!id")], "started once")

    def test_one_that_was_open_and_is_closed_just_goes(self):
        self.appear()
        self.hold()
        self.keepers[-1].says(e="gone", id="a", why="closed")
        self.assertTrue(until(lambda: self.said[-1] == {"do": "gone", "id": "a", "text": ""}))

    def test_a_page_that_loads_again_gives_everything_back(self):
        self.appear()
        self.hold()
        self.panels.told({"do": "fresh"})
        self.assertEqual([one["how"] for one in self.told("give")], ["behind"])

    def test_when_the_keeper_is_ended_the_next_one_puts_back_what_it_held(self):
        self.appear()
        self.hold()
        self.panels.note.write_text("[]", "utf-8")
        self.keepers[0].dies()
        self.assertTrue(until(lambda: len(self.keepers) == 2))
        self.assertIn("would not stay", self.said[-1]["text"])

    def test_nothing_is_started_at_the_start_when_nothing_was_left(self):
        self.panels.put_back()
        self.assertEqual(self.keepers, [])
        self.panels.note.write_text("[]", "utf-8")
        self.panels.put_back()
        self.assertEqual(len(self.keepers), 1)

    def test_closing_ends_the_keepers_input_which_gives_everything_back(self):
        self.appear()
        self.hold()
        self.panels.close()
        self.assertTrue(self.keepers[0].over)

    def test_the_app_in_use_is_told(self):
        self.appear()
        self.hold()
        self.keepers[-1].says(e="front", on=True)
        self.assertTrue(until(lambda: self.panels.front))


class TestAsking(PanelCase):
    def test_the_window_is_asked_to_put_a_panel_up(self):
        self.assertEqual(self.panels.open("spotify"), "")
        self.assertEqual(self.said, [{"do": "open", "app": "Spotify"}])
        self.assertEqual(self.panels.told({"do": "wanted"}), {"wanted": "Spotify"}, "for a window that was opened for it")

    def test_when_no_window_answers_the_app_is_opened_all_the_same(self):
        self.panels.open("spotify")
        self.assertTrue(until(lambda: self.did == [("app", "Spotify!id")]))

    def test_without_a_window_of_its_own_and_on_a_mac_it_opens_beside_with_the_reason(self):
        self.host = 0
        self.assertIn("is open in its own window", self.panels.open("spotify"))
        with mock.patch.object(apppanels.system, "kind", lambda: "mac"):
            self.assertIn("on a Mac yet", self.panels.open("spotify"))
        self.assertEqual((self.did, self.said), ([("app", "Spotify!id")] * 2, []))

    def test_an_app_that_is_not_here_is_not_guessed(self):
        with self.assertRaisesRegex(ValueError, "did not find an app called blorptool"):
            self.panels.open("blorptool")
        self.assertIsNone(self.panels.known("jarvis"))


class TestWords(PanelCase):
    def setUp(self):
        super().setUp()
        self.quick = quick.Quick(self.cfg, self.apps, reminders.Reminders(self.cfg), lambda kind, value=None: self.did.append((kind, value)) or "")
        self.quick.held, self.quick.panels = self.panels, {"open": [], "gone": []}

    def test_a_panel_is_asked_for(self):
        for said in ("open spotify as a panel", "open Spotify in a panel", "please open the spotify app as a panel", "show me spotify in a side panel", "put spotify in a panel", "pull up spotify", "pull spotify up", "open google chrome as a panel"):
            self.did.clear()
            got = self.quick.handle(said)
            self.assertIsNotNone(got, said)
            self.assertEqual(self.did, [("panel", "google chrome" if "chrome" in said else "spotify")], said)

    def test_plain_open_stays_plain_open(self):
        self.quick.handle("open spotify")
        self.assertEqual(self.did[0][0], "app")

    def test_websites_and_own_panels_and_guesses_are_left_alone(self):
        for said in ("pull up youtube", "pull up the weather", "pull up my calendar", "pull up the report from yesterday", "pull up blorptool", "open it as a panel", "pull up spotify and play jazz"):
            self.quick.handle(said)
            self.assertNotIn("panel", [kind for kind, _ in self.did], said)

    def test_pull_up_is_for_talk_and_as_a_panel_works_anywhere(self):
        self.quick.panels = None
        self.quick.handle("pull up spotify")
        self.assertNotIn("panel", [kind for kind, _ in self.did])
        self.assertIsNotNone(self.quick.handle("open spotify as a panel"))
        self.did.clear()
        self.quick.typed = True
        self.quick.handle("pull up spotify")
        self.assertEqual(self.did, [("panel", "spotify")], "typed in the chat it is meant for JARVIS's window too")
        self.quick.handle("OPEN  the spotify app AS A PANEL!! \U0001F3B5")
        self.assertEqual(len(self.did), 2)

    def test_not_when_jarvis_may_not_control_the_computer(self):
        self.assertIsNone(self.quick.handle("open spotify as a panel", allow_pc=False))
        self.assertEqual(self.did, [])

    def test_given_back_in_words(self):
        self.quick.panels = {"open": ["app window program spotify"], "gone": []}
        for said in ("give spotify back", "let spotify go", "let go of spotify", "take spotify out of the panel"):
            self.assertEqual(self.quick.handle(said).ui, "pull:free spotify", said)
        self.quick.panels = {"open": ["weather forecast pune"], "gone": []}
        self.assertIsNone(self.quick.handle("give spotify back"))


class TestRules(EngineTestCase):
    def test_it_is_held_to_the_same_rules_as_opening_an_app(self):
        for level in ("sending", "all", "plan"):
            for more in ({}, {"exposed": True}, {"exposed": True, "private": True}):
                ctx = policy.Context(level=level, **more)
                verdicts = [policy.decide(tool, args, ctx).verdict for tool, args in (("open_app", {"name": "Spotify"}), ("pull_up", {"what": "app", "name": "Spotify"}))]
                self.assertEqual(verdicts[0], verdicts[1], (level, more))
        self.assertEqual(policy.decide("pull_up", {"what": "app", "name": "Spotify", "do": "away"}, policy.Context(level="all")).verdict, policy.ALLOW, "putting away starts nothing")

    def test_never_from_a_phone(self):
        self.assertIn("pull_up", phone_link.SHOWN_HERE)
        self.assertTrue(any("pull_up" in value for value in vars(phone).values() if isinstance(value, frozenset)))


class TestTheAssistant(AssistantCase):
    def test_an_app_that_is_held_counts_as_jarvis_in_use(self):
        agent = self.make()
        agent.shell = mock.Mock(**{"alive.return_value": True, "main_focused.return_value": False})
        with mock.patch.dict(os.environ):
            os.environ.pop("JCC_NO_SCREEN", None)
            self.assertFalse(agent.main_in_front())
            agent.app_panels.front = True
            self.assertTrue(agent.main_in_front())

    def test_the_tool_says_what_came_of_it(self):
        agent = self.make()
        with mock.patch.object(agent.app_panels, "open", return_value="") as opened:
            self.assertIn("in a panel", agent.pull_up("app", "Spotify", "open", ""))
            opened.assert_called_once_with("Spotify")
        with mock.patch.object(agent.app_panels, "open", return_value="Spotify is open in its own window."):
            self.assertIn("Tell the user", agent.pull_up("app", "Spotify", "open", ""))
        with mock.patch.object(agent.app_panels, "open", side_effect=ValueError("I did not find it.")):
            self.assertIn("open_website", agent.pull_up("app", "Nothing", "open", ""))

    def asked(self, agent, why):
        """Typed, and then it cannot be held. What the chat says in the end."""
        with mock.patch.object(agent.app_panels, "open", return_value=""), mock.patch.object(agent.app_panels, "host_can", return_value=True), \
                mock.patch.object(agent.app_panels, "known", return_value=("Spotify", None)):
            agent.quick.act = lambda kind, value=None: agent.app_panels.open(value)
            out = agent.say("open spotify as a panel")
        answer = lambda: Chats(agent.cfg).get(out["chat"])["messages"][-1]
        self.assertEqual((answer()["content"], answer()["steps"]), ("Opening Spotify.", ["Opening Spotify as a panel"]))
        if why:
            agent.app_panels._untrue("Spotify", why)
            until(lambda: answer()["content"] == why)
        return answer(), len(Chats(agent.cfg).get(out["chat"])["messages"])

    def test_the_chat_says_what_became_of_it(self):
        why = apppanels.WHY["late"].format(app="Spotify")
        agent = self.make()
        message, count = self.asked(agent, why)
        self.assertEqual((message["content"], message["steps"], message["status"], count), (why, ["Opened Spotify"], "done", 2))
        self.assertTrue(until(lambda: any(e["k"] == "app" and e.get("do") == "chat" for e in agent.poll(0)["events"])), "an open chat is drawn again")

    def test_a_failure_before_the_chat_was_written_is_not_lost_and_an_old_one_is_not_told_again(self):
        panels, heard = self.make().app_panels, []
        panels._untrue("Spotify", "No.")
        panels.kept("Spotify", heard.append)
        self.assertEqual(heard, ["No."])
        panels.kept("Spotify", heard.append)
        panels.clock = lambda: time.monotonic() + 600
        panels._untrue("Spotify", "Much later.")
        time.sleep(0.1)
        self.assertEqual(heard, ["No."], "it had been held for a long time: that it opened was true")

    def test_the_window_number_is_only_taken_from_its_own_open_window(self):
        agent = self.make()
        self.assertEqual(agent.shell_window(), 0)
        for number, open_, got in ((123, True, 123), (123, False, 0), ("123", True, 0), (True, True, 0), (-4, True, 0), (None, True, 0)):
            agent.shell = mock.Mock(**{"main_open.return_value": open_, "part.return_value": {"window": number}})
            self.assertEqual(agent.shell_window(), got, (number, open_))


class TestWhichOneIsMeant(PanelCase):
    """Two apps in panels, and JARVIS clicked: the one that had the keyboard last is meant, never merely the one on top."""
    def setUp(self):
        super().setUp()
        self.small = set()
        self.panels.minimised = lambda window: window in self.small

    def two(self):
        self.appear()
        self.hold()
        self.appear(6, "Drawing - Sketch Book", "Sketch Book")
        self.panels.told({"do": "want", "id": "b", "app": "sketch book"})
        self.panels.told({"do": "frame", "id": "b", "frame": [700, 20, 600, 400], "show": True, "n": 1})
        self.assertTrue(until(lambda: len(self.told("hold")) == 2))
        self.keepers[-1].says(e="held", id="b")
        self.assertTrue(until(lambda: self.panels.rows["b"].get("seen")))

    def used(self, window):
        self.keepers[-1].says(e="used", window=window)
        self.assertTrue(until(lambda: self.panels.recent[:1] == [window]))

    def test_the_one_used_last_whichever_lies_on_top(self):
        self.two()
        for window in (5, 6, 5):
            self.used(window)
            for rows in (self.windows.rows, self.windows.rows[::-1]):
                self.windows.rows = rows
                self.assertEqual(self.panels.meant(), {"window": window})

    def test_not_known_is_asked_and_never_guessed(self):
        self.two()
        self.assertEqual(self.panels.meant(), {"ask": ["Sketch Book", "Spotify"]})

    def test_one_app_needs_no_question_and_none_changes_nothing(self):
        self.assertEqual(self.panels.meant(), {})
        self.appear()
        self.hold()
        self.assertEqual(self.panels.meant(), {"window": 5})

    def test_another_program_used_last_is_the_one_unless_it_was_put_out_of_sight(self):
        self.appear(9, "Letter", "Writer")
        self.two()
        self.used(5)
        self.used(9)
        self.assertEqual(self.panels.meant(), {"window": 9})
        self.small.add(9)
        self.assertEqual(self.panels.meant(), {"window": 5})

    def test_one_that_was_put_away_is_no_longer_meant(self):
        self.two()
        self.used(6)
        self.used(5)
        self.panels._over(self.panels.rows["a"])
        self.assertEqual(self.panels.meant(), {"window": 6})
        self.panels._over(self.panels.rows["b"])
        self.assertEqual((self.panels.meant(), self.panels.recent), ({}, []), "what was used in between is not heard, so nothing old is kept")

    def test_the_keeper_tells_each_change_of_the_keyboard_but_not_jarvis_own(self):
        said, pids = [], {1: 100, 5: 500, 6: 600}
        user = SimpleNamespace(GetForegroundWindow=lambda: 0, GetAncestor=lambda h, _how: h)
        keeper = SimpleNamespace(screen=SimpleNamespace(user=user, pid=pids.get), apps={"a": SimpleNamespace(window=5), "b": SimpleNamespace(window=6)},
                                 host=1, front=False, last=0, say=said.append)
        for window in (5, 5, 1, 5, 6, 1):
            appkeep.Keeper.used(keeper, window)
        self.assertEqual([one["window"] for one in said if one["e"] == "used"], [5, 5, 6])

    def test_live_mode_reads_the_one_used_last_and_nothing_when_it_is_not_known(self):
        rows = [{"handle": 1, "title": "JARVIS · Workspace"}, {"handle": 5, "title": "One"}, {"handle": 6, "title": "Two"}]
        with mock.patch("jcc.winctl.windows", return_value=rows), mock.patch("jcc.winctl.foreground", return_value=1), mock.patch("jcc.winctl.app_of", return_value=""):
            self.assertEqual(liveview._front(lambda: {"window": 6})[0], 6)
            self.assertEqual(liveview._front(lambda: {"window": 5})[0], 5)
            self.assertIsNone(liveview._front(lambda: {"ask": ["A", "B"]}))
            self.assertEqual(liveview._front()[0], 5)
        with mock.patch("jcc.winctl.windows", return_value=rows), mock.patch("jcc.winctl.foreground", return_value=5), mock.patch("jcc.winctl.app_of", return_value=""):
            self.assertEqual(liveview._front(lambda: {"ask": ["A", "B"]})[0], 5, "it is in front itself: nothing to ask")

    def test_the_tools_work_in_it_or_refuse_and_say_what_to_ask(self):
        titles, told = {1: "JARVIS · Workspace", 5: "One", 6: "Two"}, {}
        windows = SimpleNamespace(foreground=lambda: 1, title=lambda h: titles.get(h, ""), exists=lambda h: h in titles, all=lambda: [{"handle": h, "title": t} for h, t in titles.items()])
        def tools():
            made = voice_tools.Toolbox.__new__(voice_tools.Toolbox)
            made.win, made.working, made._turn, made._turn_at, made.meant = windows, 0, "", 0.0, {}
            made.service = lambda op, body: {"turn": "t", "meant": told}
            return made
        told = {"window": 6}
        self.assertEqual(tools()._target(), (6, "Two"))
        told = {"ask": ["Sketch Book", "Spotify"]}
        with self.assertRaises(voice_tools.Refused) as refused:
            tools()._target()
        self.assertIn("Sketch Book and Spotify are both open in panels", str(refused.exception))
        self.assertIn("ask the user which", str(refused.exception))
        told = {}
        self.assertEqual(tools()._target(), (5, "One"), "no panels: the window just behind JARVIS, as always")

    def test_the_line_about_the_screen_names_it_first_or_says_that_it_is_not_known(self):
        rows = [{"handle": 5, "title": "One"}, {"handle": 6, "title": "Two"}]
        self.assertTrue(assistant.situation(rows, meant=lambda: {"window": 6}).startswith('On screen, in front: "Two"'))
        line = assistant.situation(rows, meant=lambda: {"ask": ["A", "B"]})
        self.assertNotIn("in front", line)
        self.assertIn("ask which is meant", line)


class TestTheKeepersRules(unittest.TestCase):
    HOST, APP, ASKS, OTHER = 1, 2, 3, 9          # (JARVIS, the app held, the app's own question, somebody else's window)

    def pile(self, order, show=True):
        return appkeep.pile(order, self.HOST, [self.ASKS, self.APP], show)

    def test_the_question_of_an_app_lies_over_the_app_and_both_over_jarvis(self):
        self.assertEqual(self.pile([9, 1, 3, 2]), [(3, "over"), (2, "over")])
        self.assertEqual(self.pile([9, 3, 2, 1]), [], "right already: nothing is moved, so nothing goes round in circles")

    def test_out_of_sight_is_under_jarvis(self):
        self.assertEqual(self.pile([3, 2, 1, 9], show=False), [(2, "under"), (3, "under")])
        self.assertEqual(self.pile([1, 3, 2, 9], show=False), [])

    def test_jarvis_comes_along_only_from_behind_other_programs(self):
        self.assertTrue(appkeep.brings([2, 9, 1], self.HOST, [self.APP], {9}))
        self.assertFalse(appkeep.brings([2, 1, 9], self.HOST, [self.APP], {9}))

    def looked(self, times, size=(870, 669)):
        """An app that is held, at `size`, in a panel that became 500 by 300: what is said when it is looked at at these times."""
        user = mock.Mock()
        screen = SimpleNamespace(user=user, rect=lambda _h: [10, 10, 10 + size[0], 10 + size[1]], edge=lambda _h: (0, 0, 0, 0), order=lambda: [], family=lambda _w, _o: [])
        held = appkeep.Held.__new__(appkeep.Held)
        held.__dict__.update(id="a", window=5, frame=[0, 0, 500, 300], box=[10, 10, 500, 300], low=False, moving=False, since=0.0, sized=([870, 669], 1.0), told=True, fits=True,
                             pulls=appkeep.Often(9, 1.0), until=0.0, was={})
        said = []
        keeper = SimpleNamespace(screen=screen, host=1, say=said.append, stack=lambda _s: None, give=lambda _h, why: said.append({"gave": why}))
        keeper.too_large = lambda one, seen: appkeep.Keeper.too_large(keeper, one, seen)
        for now in times:
            with mock.patch.object(appkeep.time, "monotonic", return_value=now):
                appkeep.Keeper.look_again(keeper, held)
        return said, user.SetWindowPos.called, held.until

    def test_an_app_that_is_late_to_get_smaller_is_not_taken_for_one_that_cannot(self):
        said, asked_again, until_ = self.looked((50.0, 50.2, 50.5))
        self.assertEqual(said, [])
        self.assertTrue(asked_again)
        self.assertGreater(until_, 50.5, "it is looked at again")

    def test_one_that_stays_too_large_is_said_so(self):
        self.assertEqual(self.looked((50.0, 50.5, 50.8))[0], [{"e": "big", "id": "a", "least": [870, 669]}])

    def test_two_programs_that_both_insist_do_not_go_on_for_ever(self):
        now = [0.0]
        often = appkeep.Often(3, 1.0, lambda: now[0])
        self.assertEqual([often.yes() for _ in range(5)], [True, True, True, False, False])
        now[0] = 1.5
        self.assertTrue(often.yes())

    def test_same_window_only(self):
        row = {"window": 5, "pid": 7, "started": 99, "program": "c:/a.exe", "class": "Edit"}
        self.assertTrue(appkeep.same(row, dict(row)))
        for key, other in (("pid", 8), ("started", 100), ("program", "c:/b.exe"), ("class", "Main")):
            self.assertFalse(appkeep.same(row, {**row, key: other}), key + ": Windows uses window numbers again")

    def test_near_allows_a_pixel_or_two_and_no_more(self):
        self.assertTrue(appkeep.near([0, 0, 100, 100], [1, 0, 100, 99]))
        self.assertFalse(appkeep.near([0, 0, 100, 100], [30, 0, 130, 100]))

    def test_the_note_is_written_whole_and_gone_when_empty(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "note.json"
            note = appkeep.Note(path)
            note.keep("a", {"window": 5})
            self.assertEqual(len(json.loads(path.read_text("utf-8"))), 1)
            note.drop("a")
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
