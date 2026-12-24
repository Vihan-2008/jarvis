"""Fewer steps for the same task: one-key browser and page commands done at once, a window's text read in one step, and
several steps done in one call. With stand-ins throughout: no key is pressed and no window is read on this PC."""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jcc import assistant, phone, policy, quick, standin, system, uia, voice_tools
from tests.helpers import EngineTestCase, as_windows
from tests.test_assistant_voice import FakeControls, FakeDesktop
from tests.test_overlay import Hand, Seen


class TestOneKeyCommands(EngineTestCase):
    def setUp(self):
        super().setUp()
        from jcc import config, reminders
        cfg = config.load()
        self.done, self.title = [], "Inbox - Gmail - Google Chrome"

        def act(kind, value=None):
            self.done.append((kind, value))
            if kind == "keys":
                return self.title if self.title and (not value[1] or voice_tools.BROWSER.search(self.title)) else None
            return None

        self.quick = quick.Quick(cfg, quick.Apps(cfg, runner=lambda *a, **k: ""), reminders.Reminders(cfg), act=act)

    def keys(self, said):
        self.done.clear()
        result = self.quick.handle(said)
        pressed = [value[0] for kind, value in self.done if kind == "keys"]
        return (pressed[0] if pressed else None), result

    def test_what_is_one_key_in_a_browser_is_done_with_that_key(self):
        for said, key in (("new tab", "ctrl+t"), ("Open a new tab", "ctrl+t"), ("close this tab", "ctrl+w"), ("close the tab please", "ctrl+w"),
                          ("reopen the closed tab", "ctrl+shift+t"), ("next tab", "ctrl+tab"), ("go to the previous tab", "ctrl+shift+tab"),
                          ("go back", "alt+left"), ("Jarvis, go forward", "alt+right"), ("go back a page", "alt+left"), ("refresh the page", "f5"), ("reload", "f5"),
                          ("scroll down", "pagedown"), ("scroll up a bit", "pageup"), ("scroll to the top", "ctrl+home"),
                          ("go to the bottom of the page", "ctrl+end")):
            pressed, result = self.keys(said)
            self.assertEqual(pressed, key, said)
            self.assertEqual(result.say, "Done.", said)
            self.assertIn("Gmail", result.steps[0], "what was done, and where")

    def test_longer_or_different_requests_are_left_to_the_assistant(self):
        for said in ("close all other tabs", "scroll down to the comments", "go back to the email from Epic Games", "open a new tab and search for shoes",
                     "close the tab on the left", "what is the next tab", "next page", "previous page", "forward", "back", "go up", "go down"):
            pressed, _ = self.keys(said)
            self.assertIsNone(pressed, said)

    def test_tab_keys_are_for_a_browser_but_scrolling_is_for_any_window(self):
        self.title = "Untitled - Notepad"
        pressed, result = self.keys("close this tab")
        self.assertIsNone(result, "not a browser: the assistant looks at what the window is")
        pressed, result = self.keys("scroll down")
        self.assertEqual((pressed, result.say), ("pagedown", "Done."))
        self.title = ""                                      # no window to press it in
        self.assertIsNone(self.keys("go back")[1])

    def test_finding_out_which_command_it_is_presses_nothing(self):
        self.done.clear()
        self.assertEqual(self.quick.probe("go back"), ["page"])
        self.assertEqual(self.done, [])
        self.assertIn("page", quick.ABOUT)

    def test_with_pc_control_off_nothing_is_pressed(self):
        self.done.clear()
        self.assertIsNone(self.quick.handle("new tab", allow_pc=False))
        self.assertEqual(self.done, [])


class TestTheTextOfAWindow(unittest.TestCase):
    def test_in_a_browser_only_the_page_is_read_and_each_thing_once(self):
        rows = [("Button", "Minimize"), ("TabItem", "Inbox - Gmail"), ("Edit", "Address and search bar"), ("Document", "Terms - Gmail"),
                ("Hyperlink", "Inbox"), ("Text", "Inbox"), ("Text", "Hi,"), ("Text", "We are updating our Terms of Service."), ("Image", "Logo"),
                ("Hyperlink", "Read the terms"), ("Text", "Read the terms"), ("Edit", ""), ("Text", "x"), ("Text", "Thanks")]
        self.assertEqual(uia.page_text(rows, 1000), ("Inbox\nHi,\nWe are updating our Terms of Service.\nRead the terms\nThanks", False))

    def test_a_long_text_is_cut_at_a_whole_piece_and_says_so(self):
        rows = [("Text", f"Line number {n} of the letter.") for n in range(100)]
        text, cut = uia.page_text(rows, 300)
        self.assertTrue(cut and len(text) <= 300 and text.endswith("of the letter."))
        self.assertEqual(uia.page_text(rows[:3], 300)[1], False)

    def test_a_window_that_is_not_a_browser_is_read_from_the_start(self):
        self.assertEqual(uia.page_text([("Text", "Shopping list"), ("ListItem", "Milk"), ("ListItem", "Bread")], 100)[0], "Shopping list\nMilk\nBread")


class Pages(FakeControls):
    """Windows' list of controls, and the text of the window."""

    text, cut = "Hi,\nWe are updating our Terms of Service.", False

    def call(self, payload, timeout=10.0):
        if payload["op"] == "text":
            self.calls.append(payload)
            return {"title": "Terms - Gmail - Google Chrome", "text": self.text, "cut": self.cut}
        return super().call(payload, timeout)


@as_windows
class TestFewerCalls(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="jcc-faster-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.level, self.asked, self.gated, self.title = "sending", [], [], "Untitled - Notepad"
        self.desktop, self.controls, self.screen = FakeDesktop(), Pages(), Seen()

        def service(op, payload):
            if op == "turn":
                return {"turn": "t1"}
            self.gated.append((payload["tool"], payload["control"]))
            ctx = policy.Context(window=payload["window"], control=payload["control"], state_dir=str(self.tmp), level=self.level)
            decision = policy.decide(payload["tool"], payload["args"], ctx)
            if decision.verdict == policy.DENY:
                return {"ok": False, "reason": decision.reason}
            if policy.needs_owner(decision, ctx):
                self.asked.append(decision.question)
                return {"ok": False}
            return {"ok": True}

        self.box = voice_tools.Toolbox(self.desktop, service, lambda *a: (0, ""), self.controls,
                                       windows=voice_tools._OneWindow(type("D", (), {"window_title": lambda s: self.title})(), lambda: 77))
        self.box.state_dir, self.box.screen = self.tmp, self.screen
        patch = mock.patch.object(voice_tools.time, "sleep", lambda seconds: None)
        patch.start()
        self.addCleanup(patch.stop)

    def call(self, tool, **args):
        return voice_tools.handle(self.box, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})["result"]

    def text(self, tool, **args):
        return self.call(tool, **args)["content"][0]["text"]

    # ------------------------------------------------------------------ reading
    def test_the_whole_text_of_a_window_in_one_call(self):
        said = self.text("read_window")
        self.assertIn("We are updating our Terms of Service.", said)
        self.assertIn('The text of "Terms - Gmail - Google Chrome"', said)
        self.assertNotIn("There is more", said)
        self.assertEqual(self.desktop.done, [], "nothing is pressed or scrolled to read")
        self.assertEqual(self.asked, [])

    def test_a_long_text_comes_in_parts(self):
        self.controls.text = "\n".join(f"Line {n} of a very long letter." for n in range(600))
        first = self.text("read_window")
        self.assertIn(f"read_window with start {voice_tools.READ_MOST}", first)
        rest = self.text("read_window", start=voice_tools.READ_MOST)
        self.assertIn(f"from character {voice_tools.READ_MOST}", rest)
        self.assertIn("Line 599", self.text("read_window", start=len(self.controls.text) - 200))
        self.assertIn("That was all", self.text("read_window", start=10 ** 6))

    def test_a_private_window_is_not_read_and_a_key_in_the_text_is_not_passed_on(self):
        self.controls.text = "Your key is sk-ant-api03-" + "a" * 40
        self.assertNotIn("sk-ant-api03", self.text("read_window"))
        self.title = "Sign in - HDFC NetBanking"
        self.assertTrue(self.call("read_window")["isError"])

    def test_a_window_that_has_not_given_its_page_yet_is_asked_again(self):
        answers = [{"title": "Notes - SomeApp", "text": "Minimize\nMaximize\nClose", "cut": False, "page": False},
                   {"title": "Notes - SomeApp", "text": "The real text of the page.", "cut": False, "page": True}]
        self.controls.call = lambda payload, timeout=10.0: answers.pop(0) if len(answers) > 1 else answers[0]
        self.assertIn("The real text of the page.", self.text("read_window"))

    def test_a_window_with_no_text_says_to_look_instead(self):
        self.controls.text = ""
        reply = self.call("read_window")
        self.assertTrue(reply["isError"])
        self.assertIn("see_screen", reply["content"][0]["text"])

    def test_what_was_read_makes_the_chat_careful_like_any_look_at_the_screen(self):
        self.assertEqual(policy.marks("read_window", {}), (True, True))
        self.assertEqual(policy.marks("do_steps", {}), (True, True))

    # ------------------------------------------------------------------ several steps in one call
    def steps(self, *steps):
        return self.call("do_steps", steps=[{"tool": tool, "arguments": args} for tool, args in steps])

    def test_several_steps_are_done_in_order_and_the_window_is_described_afterwards(self):
        reply = self.steps(("click_control", {"name": "bold"}), ("type_into", {"text": "hello", "name": "to"}), ("press_keys", {"keys": "tab"}))
        said = reply["content"][0]["text"]
        self.assertNotIn("isError", reply)
        self.assertEqual([line.split(":")[0] for line in said.splitlines()[:3]], ["1. click_control", "2. type_into", "3. press_keys"])
        self.assertIn("All 3 done.", said)
        self.assertIn("now shows: Edit: To", said)
        self.assertIn("Button: Send", said)
        self.assertEqual(self.desktop.done, [{"action": "key", "keys": "tab"}])
        self.assertEqual([tool for tool, _ in self.gated], ["click_control", "type_into", "press_keys", "list_controls"], "each step asks for itself")
        self.assertEqual(self.gated[0][1], "Bold", "with the control it is about to press")

    def test_it_stops_at_the_first_step_that_does_not_work(self):
        said = self.steps(("click_control", {"name": "bold"}), ("click_control", {"name": "no such button"}), ("press_keys", {"keys": "enter"}))["content"][0]["text"]
        self.assertIn("Stopped there: step 2 did not work, so the 1 after it were not done.", said)
        self.assertEqual(self.desktop.done, [])

    def test_a_step_that_needs_a_yes_is_not_slipped_through_among_the_others(self):
        said = self.steps(("type_into", {"text": "hi", "name": "to"}), ("click_control", {"name": "send"}), ("press_keys", {"keys": "enter"}))["content"][0]["text"]
        self.assertEqual(len(self.asked), 1, "Send is asked about, exactly as when it is pressed alone")
        self.assertIn("step 2 did not work", said)
        self.assertFalse([c for c in self.controls.calls if c["op"] == "press"], "and without a yes it is not pressed")
        self.assertEqual(self.desktop.done, [], "nor is anything after it done")

    def test_a_step_that_brings_up_another_window_stops_the_rest(self):
        def press(keys):
            self.box.working = 99                    # (a dialog came up and is now the window being worked in)
            return "Pressed " + keys + "."

        self.box.press_keys = press
        said = self.steps(("press_keys", {"keys": "ctrl+s"}), ("type_text", {"text": "report"}), ("press_keys", {"keys": "enter"}))["content"][0]["text"]
        self.assertIn("after step 1 another window is the one being worked in, so the 2 after it were not done", said)
        self.assertEqual(self.desktop.done, [], "what was planned for the first window is not typed into the dialog unseen")

    def test_switching_windows_on_purpose_is_a_step_like_any_other(self):
        self.box.focus_window = lambda title: setattr(self.box, "working", 77) or "Switched."
        self.box.working = 5
        said = self.steps(("focus_window", {"title": "notepad"}), ("press_keys", {"keys": "tab"}))["content"][0]["text"]
        self.assertIn("All 2 done.", said)

    def test_the_owners_mouse_stops_the_rest(self):
        self.box.hands = Hand("busy")
        said = self.steps(("click_control", {"name": "bold"}), ("press_keys", {"keys": "enter"}), ("press_keys", {"keys": "tab"}))["content"][0]["text"]
        self.assertIn("step 2 did not work, so the 1 after it were not done", said)
        self.assertIn("using the mouse", said)

    def test_only_steps_that_can_be_planned_ahead_and_no_more_than_six(self):
        for steps in ([("click", {"x": 1, "y": 2})], [("run_command", {"command": "dir"})], [("do_steps", {"steps": []})], [("send_email", {"to": "a@example.com"})],
                      [("press_keys", {"keys": "tab"})] * 7, []):
            reply = self.steps(*steps)
            self.assertTrue(reply["isError"], steps)
        self.assertTrue(self.call("do_steps", steps="press enter")["isError"])
        self.assertEqual(self.desktop.done, [], "a list with one step that is not allowed does none of it")
        self.assertEqual(self.gated, [])

    def test_each_step_is_kept_in_the_log(self):
        self.steps(("press_keys", {"keys": "tab"}), ("type_text", {"text": "private words"}))
        import json
        rows = [json.loads(line) for line in (self.tmp / "assistant-log.jsonl").read_text("utf-8").splitlines()]
        self.assertEqual([(row["tool"], row.get("step")) for row in rows], [("press_keys", 1), ("type_text", 2), ("do_steps", None)])


class TestWhereTheNewToolsAre(unittest.TestCase):
    def test_they_are_everyday_tools_on_windows_and_a_mac(self):
        for platform in ("win32", "darwin"):
            with mock.patch.object(system, "PLATFORM", platform):
                sent = {tool["name"] for tool in voice_tools.offered()}
                self.assertTrue({"read_window", "do_steps"} <= sent, platform)
                told = assistant.for_this_system(assistant.SYSTEM)
                self.assertTrue("do_steps" in told and "read_window" in told, platform)
        with mock.patch.object(system, "PLATFORM", "linux"):
            self.assertFalse({"read_window", "do_steps"} & {tool["name"] for tool in voice_tools.offered(full=True)})
            told = assistant.for_this_system(assistant.SYSTEM)
            self.assertFalse("do_steps" in told or "read_window" in told)

    def test_on_a_mac_the_instructions_are_about_a_mac(self):
        with mock.patch.object(system, "PLATFORM", "darwin"):
            for text in (assistant.SYSTEM, standin.SYSTEM):
                told = assistant.for_this_system(text)
                self.assertIn("their Mac", told)
                self.assertNotIn("their Windows PC", told)
                self.assertNotIn("only available on Windows", told)
                self.assertNotIn("use_outlook", told)

    def test_every_list_of_tools_knows_them(self):
        self.assertTrue({"read_window", "do_steps"} <= phone.NEVER_DO, "never for a phone turn: they read and act on the screen")
        self.assertTrue({"read_window", "do_steps", "point_at"} <= set(standin.LEAN))
        self.assertTrue({"read_window", "do_steps"} <= set(assistant.STEP_WORDS))
        self.assertIn("read_window", policy.QUIET_TOOLS)
        self.assertIn("read_window", policy.PLAN_LOOKS)
        self.assertNotIn("do_steps", policy.PLAN_LOOKS)
        self.assertTrue(set(voice_tools.STEPS) <= voice_tools.NAMES)
        self.assertNotIn("click", voice_tools.STEPS, "a place to click is not known before the step before it has landed")


if __name__ == "__main__":
    unittest.main()
