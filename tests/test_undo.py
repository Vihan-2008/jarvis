"""Putting back what JARVIS's own tools changed (jcc/undo.py and the undo tool): only what is still as JARVIS left it,
kept briefly and on this computer, never a password, gone with its chat."""
import json
import shutil
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from jcc import policy, undo, voice_tools
from tests.helpers import as_windows

CHAT, REQUEST = "20261224-101010-abcd", "20261224-101011-ef01"


class TestTheRecord(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="jcc-undo-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = types.SimpleNamespace(state_dir=self.tmp)

    def test_the_last_step_or_every_step_of_the_last_request_newest_first(self):
        undo.add(self.cfg, CHAT, "r1", {"kind": "volume", "before": 40, "after": 60}, now=1000)
        undo.add(self.cfg, CHAT, "r2", {"kind": "field", "h": 7, "title": "Form", "name": "City", "before": "", "after": "Pune"}, now=1001)
        undo.add(self.cfg, CHAT, "r2", {"kind": "tick", "h": 7, "title": "Form", "name": "Gift wrap", "before": False, "after": True}, now=1002)
        self.assertEqual([row["kind"] for row in undo.last(self.cfg, CHAT, now=1003)], ["tick"])
        self.assertEqual([row["kind"] for row in undo.last(self.cfg, CHAT, whole=True, now=1003)], ["tick", "field"], "not the request before it")
        undo.drop(self.cfg, CHAT, [row["id"] for row in undo.last(self.cfg, CHAT, whole=True, now=1003)], now=1003)
        self.assertEqual([row["kind"] for row in undo.last(self.cfg, CHAT, now=1003)], ["volume"])

    def test_it_is_kept_for_half_an_hour_and_no_longer(self):
        undo.add(self.cfg, CHAT, "r1", {"kind": "clipboard", "before": "an address", "after": "a link"}, now=1000)
        self.assertEqual(len(undo.last(self.cfg, CHAT, now=1000 + 29 * 60)), 1)
        self.assertEqual(undo.last(self.cfg, CHAT, now=1000 + 31 * 60), [])
        undo.tidy(self.cfg, now=1000 + 31 * 60)
        self.assertEqual(list((self.tmp / "undo").glob("*")), [], "and the earlier text is not left lying in the file")

    def test_nothing_that_looks_like_a_password_or_key_is_ever_kept(self):
        secret = "sk-ant-api03-" + "a" * 40
        for entry in ({"kind": "field", "h": 1, "name": "Notes", "before": secret, "after": "x"}, {"kind": "clipboard", "before": "x", "after": secret},
                      {"kind": "field", "h": 1, "name": "Notes", "before": "y" * 30000, "after": "x"}, {"kind": "window", "before": {"x": 1}, "after": None},
                      {"kind": "command", "before": "a", "after": "b"}, "nonsense"):
            self.assertFalse(undo.add(self.cfg, CHAT, "r1", entry), entry)
        self.assertFalse((self.tmp / "undo").exists())
        self.assertFalse(undo.add(self.cfg, "../../somewhere", "r1", {"kind": "volume", "before": 1, "after": 2}), "only a chat's own file")

    def test_it_goes_when_its_chat_is_deleted_for_good_and_holds_no_more_than_thirty_steps(self):
        for n in range(40):
            undo.add(self.cfg, CHAT, "r1", {"kind": "volume", "before": n, "after": n + 1}, now=1000 + n)
        self.assertEqual(len(json.loads((self.tmp / "undo" / f"{CHAT}.json").read_text("utf-8"))), undo.MOST)
        undo.forget(self.cfg, {CHAT, "another-chat-id"})
        self.assertFalse((self.tmp / "undo" / f"{CHAT}.json").exists())

    def test_the_gate_lets_undo_through_like_the_other_harmless_tools(self):
        self.assertEqual(policy.decide("undo", {}, policy.Context(level="sending")).verdict, policy.ALLOW)


class Controls:
    """The window's controls as the system reports them: boxes with their text, tick boxes with their state."""

    def __init__(self):
        self.boxes = {"City": "Delhi", "Notes": ""}
        self.ticks = {"Gift wrap": False}
        self.secret = {"Password": "hunter2"}

    def item(self, name):
        kind = "CheckBox" if name in self.ticks else "Edit"
        return {"t": kind, "n": name, "x": 5, "y": 5, "w": 80, "h": 20, "on": True, "secret": name in self.secret} if name in {**self.boxes, **self.ticks, **self.secret} else None

    def call(self, payload, timeout=10.0):
        op, name = payload["op"], payload.get("name", "")
        item = self.item(name)
        if op == "find":
            return {"item": item}
        if not item:
            return {"item": None}
        if op == "now":
            return {"item": item, "value": None if item["secret"] or name in self.ticks else self.boxes[name], "ticked": self.ticks.get(name)}
        if op == "set":
            if item["secret"]:
                return {"item": item, "how": "secret"}
            self.boxes[name] = payload["text"]
            return {"item": item, "how": "set"}
        if op == "press":
            self.ticks[name] = not self.ticks[name]
            return {"item": item, "how": "switched"}
        return {"item": item}


@as_windows
class TestUndoingWithTheTools(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="jcc-undo-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cfg = types.SimpleNamespace(state_dir=self.tmp)
        self.controls, self.clip, self.volume, self.request = Controls(), ["an address"], [40], "r1"

        def service(op, payload):
            if op == "turn":
                return {"turn": "t1"}
            if op == "did":
                return {"ok": undo.add(self.cfg, CHAT, self.request, payload["entry"])}
            if op == "undo_list":
                return {"rows": undo.last(self.cfg, CHAT, payload["whole"])}
            if op == "undone":
                return undo.drop(self.cfg, CHAT, payload["ids"]) or {"ok": True}
            return {"ok": True}                           # (the gate: every step allowed here)

        def runner(command, *more):
            if command.startswith("Get-Clipboard"):
                return 0, self.clip[0] + "\r\n"
            self.clip[0] = __import__("base64").b64decode(command.split("'")[1]).decode("utf-16-le")
            return 0, ""
        desktop = type("D", (), {"window_title": lambda s: "Order form", "scale": 1.0, "perform": lambda s, step: None, "measure": lambda s: 1.0})()
        self.box = voice_tools.Toolbox(desktop, service, runner, self.controls, windows=voice_tools._OneWindow(desktop, lambda: 77))
        self.box.state_dir = self.tmp
        self.box.screen = type("Seen", (), {"__getattr__": lambda s, name: (lambda *a, **k: None)})()
        speakers = types.SimpleNamespace(volume=lambda: self.volume[0], set_volume=lambda level: self.volume.__setitem__(0, int(level)) or self.volume[0],
                                         brightness=lambda level=None: 50)
        for patch in (mock.patch.object(voice_tools.time, "sleep", lambda seconds: None), mock.patch("jcc.winctl.volume", speakers.volume),
                      mock.patch("jcc.winctl.set_volume", speakers.set_volume)):
            patch.start()
            self.addCleanup(patch.stop)

    def test_a_box_a_tick_the_clipboard_and_the_volume_are_put_back_as_they_were(self):
        self.box.type_into("Pune", "City")
        self.box.click_control("Gift wrap")
        self.box.write_clipboard("a link")
        self.box.set_volume(70)
        self.assertEqual((self.controls.boxes["City"], self.controls.ticks["Gift wrap"], self.clip[0], self.volume[0]), ("Pune", True, "a link", 70))
        said = self.box.undo()
        self.assertIn("Put back: the volume.", said)
        self.assertEqual(self.volume[0], 40, "the last step only")
        said = self.box.undo(everything=True)
        self.assertEqual((self.controls.boxes["City"], self.controls.ticks["Gift wrap"], self.clip[0]), ("Delhi", False, "an address"))
        for words in ('the text in "City"', 'the tick box "Gift wrap"', "the clipboard"):
            self.assertIn(words, said)
        with self.assertRaises(voice_tools.Refused) as nothing:
            self.box.undo()
        self.assertIn("cannot be undone by JARVIS", str(nothing.exception), "and it says what it can never put back")

    def test_what_its_owner_changed_since_is_left_alone(self):
        self.box.type_into("Pune", "City")
        self.box.write_clipboard("a link")
        self.controls.boxes["City"] = "Pune, Maharashtra"          # (its owner typed on after JARVIS)
        self.clip[0] = "something copied later"
        said = self.box.undo(everything=True)
        self.assertEqual((self.controls.boxes["City"], self.clip[0]), ("Pune, Maharashtra", "something copied later"))
        self.assertIn("Not touched, because it was changed since JARVIS left it", said)
        self.assertNotIn("Put back", said)
        with self.assertRaises(voice_tools.Refused):
            self.box.undo()                                # (settled: not offered again)

    def test_a_password_box_is_never_read_or_kept_and_a_box_that_is_gone_says_so(self):
        with self.assertRaises(voice_tools.Refused):
            self.box.type_into("letmein", "Password")
        self.assertFalse((self.tmp / "undo").exists())
        self.box.type_into("ring the bell", "Notes")
        del self.controls.boxes["Notes"]                      # (the page moved on)
        self.assertIn("Could not be put back", self.box.undo())

    def test_a_file_jarvis_wrote_gets_its_earlier_words_back_or_goes_if_there_was_none(self):
        self.box._path = lambda path: Path(path)
        old, new = self.tmp / "list.txt", self.tmp / "fresh.txt"
        old.write_text("milk", "utf-8")
        self.box.write_file(str(old), "milk\nbread")
        self.request = "r2"
        self.box.write_file(str(new), "a new file")
        self.assertIn("the file fresh.txt", self.box.undo())
        self.assertFalse(new.exists())
        self.box.undo()
        self.assertEqual(old.read_text("utf-8"), "milk")
        self.box.write_file(str(old), "milk\neggs")
        old.write_text("milk\neggs\nand what I added myself", "utf-8")
        self.assertIn("Not touched", self.box.undo())
        self.assertIn("what I added myself", old.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
