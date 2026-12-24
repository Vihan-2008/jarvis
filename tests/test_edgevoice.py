"""The hidden Edge that speaks for JARVIS's own window (jcc/edgevoice.py), with a stand-in for Edge. Nothing is started or heard."""
import json
import queue
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from jcc import edgevoice


class Proc:
    pid = 4242
    ended = False

    def poll(self):
        return 0 if self.ended else None

    def wait(self, timeout=None):
        return 0


class Tab:
    """The page: answers what it is asked, and says each sentence the way `script` tells it to."""

    def __init__(self, pipe):
        self.pipe, self.inbox, self.asked = pipe, queue.Queue(), []

    def send(self, text):
        message = json.loads(text)
        expression = message["params"].get("expression", "")
        self.asked.append(expression or message["method"])
        value = None
        if expression == "jarvisVoice.voices()":
            value = [{"name": "Microsoft Ava Online (Natural)", "lang": "en-US"}, {"name": "Microsoft David", "lang": "en-US"}]
        self.inbox.put({"id": message["id"], "result": {"result": {"value": value}}})
        if expression.startswith("jarvisVoice.say("):
            ident = json.loads(expression[len("jarvisVoice.say("):].split(",", 1)[0])
            for what in self.pipe.script:
                self.tell(ident, what)

    def tell(self, ident, what):
        self.inbox.put({"method": "Runtime.bindingCalled", "params": {"name": "said", "payload": json.dumps({"id": ident, "what": what})}})

    def receive(self):
        message = self.inbox.get()
        if message is None:
            raise OSError("closed")
        return message


class Pipe:
    def __init__(self):
        self.alive, self.script, self.tab = True, ["start", "word", "end"], Tab(self)

    def call(self, method, params=None, timeout=0):
        return {"targetInfos": [{"type": "page", "targetId": "p"}]}

    def attach(self, target):
        return self.tab

    def close(self):
        self.alive = False
        self.tab.inbox.put(None)


class EdgeVoice(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pipe, self.started = Pipe(), []
        kill = mock.patch.object(edgevoice.system, "kill_tree")
        self.kill = kill.start()
        self.addCleanup(kill.stop)
        self.voice = edgevoice.EdgeVoice(Path(folder.name), find=lambda: "edge", start=self.start)
        self.addCleanup(self.voice.close)

    def start(self, exe, options):
        self.started.append(options)
        return Proc(), self.pipe

    def test_a_sentence_is_said_and_followed_word_by_word(self):
        self.assertEqual(list(self.voice.say("a", 'Say "hi"\n now', lang="en-US", rate=9)), ["start", "word", "end"])
        told = self.pipe.tab.asked[-1]
        self.assertIn(json.dumps('Say "hi" now'), told, "quoted, so what is said can never run as code")
        self.assertIn('"rate": 2.0', told, "a rate Edge takes")
        self.assertEqual(list(self.voice.say("b", "Again")), ["start", "word", "end"])
        self.assertEqual(len(self.started), 1, "one Edge for all of it")
        self.assertFalse(self.voice.lines)

    def test_only_natural_voices_are_offered(self):
        self.assertEqual([v["name"] for v in self.voice.voices()], ["Microsoft Ava Online (Natural)"])

    def test_without_edge_the_window_is_told_at_once_and_it_is_not_tried_for_every_sentence(self):
        find = mock.Mock(return_value=None)
        voice = edgevoice.EdgeVoice(self.voice.profile.parent, find=find)
        self.assertEqual(list(voice.say("a", "Hello")), ["error"])
        self.assertEqual(list(voice.say("b", "Hello")), ["error"])
        self.assertEqual(voice.voices(), [])
        self.assertEqual(find.call_count, 1)

    def test_nothing_to_say_starts_nothing(self):
        self.assertEqual(list(self.voice.say("a", "  ")), ["error"])
        self.voice.steer("cancel")
        self.voice.steer("pause")
        self.assertFalse(self.started)
        with self.assertRaises(ValueError):
            self.voice.steer("alert(1)")

    def test_a_cancel_ends_what_is_being_said_and_leaves_edge_ready(self):
        self.pipe.script = ["start"]
        said = self.voice.say("a", "A long one")
        self.assertEqual(next(said), "start")
        self.voice.steer("pause")
        self.voice.steer("cancel")
        self.assertEqual(list(said), ["end"])
        self.assertIn("speechSynthesis.resume()", self.pipe.tab.asked[-1], "a pause does not outlive a cancel")
        self.assertFalse(self.voice.held)

    def test_edge_ending_in_the_middle_is_an_error_not_a_wait(self):
        self.pipe.script = ["start"]
        said = self.voice.say("a", "A long one")
        next(said)
        threading.Timer(0.05, self.pipe.close).start()
        self.assertEqual(list(said), ["error"])
        self.assertFalse(self.voice.running())

    def test_it_closes_after_minutes_without_a_word_and_not_while_speaking(self):
        list(self.voice.say("a", "Hello"))
        self.voice.idle_check()
        self.assertTrue(self.voice.running())
        self.voice.used -= edgevoice.QUIET + 1
        self.voice.lines["b"] = queue.Queue()
        self.voice.idle_check()
        self.assertTrue(self.voice.running())
        self.voice.lines.clear()
        self.voice.idle_check()
        self.assertFalse(self.voice.running())
        self.kill.assert_called_once_with(4242)

    def test_only_windows_has_it(self):
        with mock.patch.object(edgevoice.system, "kind", return_value="mac"):
            self.assertIsNone(edgevoice.find_edge())


if __name__ == "__main__":
    unittest.main()
