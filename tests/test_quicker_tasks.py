"""Tasks that take no longer than they need: look-ups done at the same time, waits that end when what they wait for is
there, and a chat's file that is read once. With stand-ins throughout: nothing is opened on this PC."""
import io
import json
import threading
import time
import types
import unittest
from unittest import mock

from jcc import chats, config, voice_tools
from tests.helpers import EngineTestCase
from tests.test_understanding import Keys, Windows


def call(ident, name, **args):
    return json.dumps({"jsonrpc": "2.0", "id": ident, "method": "tools/call", "params": {"name": name, "arguments": args}}) + "\n"


class TestLookUpsTogether(unittest.TestCase):
    def run_helper(self, lines, tools):
        out = io.BytesIO()
        with mock.patch.multiple(voice_tools.Toolbox, log=lambda self, row: None, **tools), \
                mock.patch.dict("os.environ", {"JCC_VOICE_PC": "0"}), \
                mock.patch.object(voice_tools.sys, "stdin", types.SimpleNamespace(buffer=io.BytesIO("".join(lines).encode()))), \
                mock.patch.object(voice_tools.sys, "stdout", types.SimpleNamespace(buffer=out)):
            voice_tools.main()
        return [json.loads(line) for line in out.getvalue().splitlines()]

    def test_two_look_ups_are_done_at_the_same_time_and_a_change_waits_for_them(self):
        both, order = threading.Barrier(2, timeout=10), []

        def weather(self, place):
            both.wait()                      # (each waits for the other: one after the other would never get past this)
            order.append("weather")
            return "Sunny in " + place

        def set_timer(self, duration, label=""):
            order.append("timer")
            return "Set."
        said = self.run_helper([call(1, "weather", place="Lisbon"), call(2, "weather", place="Porto"), call(3, "set_timer", duration="5 minutes")],
                               {"weather": weather, "set_timer": set_timer})
        self.assertEqual(order, ["weather", "weather", "timer"])
        self.assertEqual({row["id"]: row["result"]["content"][0]["text"] for row in said}, {1: "Sunny in Lisbon", 2: "Sunny in Porto", 3: "Set."})

    def test_two_that_must_ask_first_ask_one_after_the_other(self):
        asking, most = [], []

        def service(op, payload):
            asking.append(1)
            most.append(len(asking))
            time.sleep(0.05)
            asking.pop()
            return {"ok": True}
        box = voice_tools.Toolbox(Keys(), service, windows=Windows({3: ("Notes", "notes")}))
        both = [threading.Thread(target=box.gate, args=("read_web_page", {"url": "https://example.com"})) for _ in range(3)]
        for one in both:
            one.start()
        for one in both:
            one.join()
        self.assertEqual(most, [1, 1, 1])

    def test_only_tools_that_change_nothing_are_called_look_ups(self):
        marked = {tool["name"] for tool in voice_tools.TOOLS if (tool.get("annotations") or {}).get("readOnlyHint")}
        self.assertEqual(marked, {"weather", "read_web_page", "find_videos"})


class TestWaitsEndWhenItIsThere(unittest.TestCase):
    def setUp(self):
        self.slept, self.windows = [], Windows({3: ("Notes", "notes")})
        self.after = lambda: None
        self.enterContext(mock.patch.object(voice_tools.time, "sleep", self.sleep))
        self.box = voice_tools.Toolbox(Keys(), lambda op, payload: {"ok": True, "permit": "p", "opened": "Calculator"}, windows=self.windows)
        self.enterContext(mock.patch.object(voice_tools.Toolbox, "log", lambda self, row: None))

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.after()

    def appears(self, at, handle, title, program):
        def after():
            if sum(self.slept) >= at:
                self.windows.rows[handle] = (title, program)
                self.windows.front = handle
        self.after = after

    def test_an_app_that_opens_quickly_is_not_waited_for_longer(self):
        self.appears(0.1, 9, "Calculator", "calculator")
        self.assertIn('Opened Calculator. The window now in front is "Calculator"', self.box.open_app("Calculator"))
        self.assertLess(sum(self.slept), 0.6)

    def test_an_app_that_opens_slowly_is_still_waited_for(self):
        self.appears(3.0, 9, "Calculator", "calculator")
        self.assertIn('The window now in front is "Calculator"', self.box.open_app("Calculator"))

    def test_a_page_counts_as_open_when_it_has_its_title(self):
        def after():
            waited = sum(self.slept)
            self.windows.rows[9] = ("New Tab - Google Chrome" if waited < 0.4 else "Example Domain - Google Chrome", "chrome")
            self.windows.front = 9
        self.after = after
        with mock.patch.object(voice_tools.webbrowser, "open", lambda url: True):
            said = self.box.open_website("https://example.com")
        self.assertIn("Example Domain", said)
        self.assertLess(sum(self.slept), 0.8)


class TestAChatIsReadOnce(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.chats, self.cid = chats.Chats(self.cfg), "20261223-120000-abcdef"
        self.path = self.cfg.vault / "Conversations" / (self.cid + ".md")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.write("Lemon cake")

    def write(self, title, extra=""):
        self.path.write_text(f"---\nid: {self.cid}\ntitle: {title}\n{extra}---\n\n# {title}\n", "utf-8")

    def test_it_is_read_from_the_disk_once_until_it_changes(self):
        reads, real = [], self.chats.vault.read
        with mock.patch.object(self.chats.vault, "read", lambda rel: reads.append(rel) or real(rel)):
            first = self.chats.get(self.cid)
            first["title"] = "changed by the one who asked"
            self.assertEqual(self.chats.get(self.cid)["title"], "Lemon cake", "nobody can alter what is kept")
            self.assertEqual(len(reads), 1)
            time.sleep(0.02)
            self.write("Plum cake")
            self.assertEqual(self.chats.get(self.cid)["title"], "Plum cake")

    def test_a_chat_made_private_or_deleted_cannot_be_had_from_what_was_kept(self):
        self.chats.get(self.cid)
        time.sleep(0.02)
        self.write("Lemon cake", "private: true\n")
        with self.assertRaises(ValueError):
            self.chats.get(self.cid)
        self.path.unlink()
        with self.assertRaises(ValueError):
            self.chats.get(self.cid)


if __name__ == "__main__":
    unittest.main()
