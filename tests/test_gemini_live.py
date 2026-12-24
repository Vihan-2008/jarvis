"""Gemini's live connection (jcc/gemini_live.py), against a stand-in for the service: no key, and nothing leaves this
computer. What only the real service can show (that it takes these messages as written) is not tested here."""
import json
from unittest import mock
import queue
import unittest

from jcc import gemini_live, wsclient


class Line:
    """A stand-in for the open line: what JARVIS sends is kept, and the test's script answers."""

    def __init__(self, service):
        self.service, self.open, self.inbox, self.sent = service, True, queue.Queue(), []

    def send(self, text):
        if not self.open:
            raise wsclient.Closed()
        message = json.loads(text)
        self.sent.append(message)
        self.service.got.append(message)
        self.service.answer(self, message)

    def say(self, message, as_bytes=False):
        text = json.dumps(message)
        self.inbox.put(text.encode() if as_bytes else text)

    def receive(self, timeout=None):
        try:
            item = self.inbox.get(timeout=min(timeout or 2, 2))
        except queue.Empty:
            raise TimeoutError("nothing yet") from None
        if isinstance(item, Exception):
            self.open = False
            raise item
        return item

    def close(self, code=1000):
        self.open = False


class Service:
    """The service: accepts the setup, then for each thing said runs the next script (a function of the line)."""

    def __init__(self, *scripts, accept=("AUDIO", "TEXT")):
        self.scripts, self.accept, self.lines, self.got, self.addresses = list(scripts), accept, [], [], []

    def connect(self, address):
        self.addresses.append(address)
        line = Line(self)
        self.lines.append(line)
        return line

    def answer(self, line, message):
        if "setup" in message:
            modes = message["setup"]["generationConfig"]["responseModalities"]
            if modes[0] in self.accept:
                line.say({"setupComplete": {}}, as_bytes=True)        # (the real service sends its messages as bytes)
            else:
                line.inbox.put(wsclient.Closed(1007, "that response modality is not supported"))
        elif "text" in message.get("realtimeInput", {}):
            (self.scripts.pop(0) if self.scripts else lambda l: says(l, "Okay."))(line)
        elif "toolResponse" in message:
            (self.after.pop(0) if getattr(self, "after", None) else lambda l: says(l, "Done."))(line)


def says(line, *pieces, usage=(900, 700, 12)):
    for piece in pieces:
        line.say({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm", "data": "AAAA"}}]}}})
        line.say({"serverContent": {"outputTranscription": {"text": piece}}})
    line.say({"serverContent": {"turnComplete": True}, "usageMetadata": {"promptTokenCount": usage[0], "cachedContentTokenCount": usage[1], "responseTokenCount": usage[2]}})


def calls(line, *tools):
    line.say({"toolCall": {"functionCalls": [{"id": f"c{n}", "name": name, "args": args} for n, (name, args) in enumerate(tools)]}})


class Helper:
    """JARVIS's tools helper, standing in: it lists two tools and writes down what was called."""

    def __init__(self):
        self.called, self.closed, self.reports = [], False, {}

    def tools(self):
        return [{"name": "click_control", "description": "Press a control by name.", "inputSchema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
                {"name": "do_steps", "description": "Several steps.", "inputSchema": {"type": "object", "properties": {"steps": {"type": "array", "maxItems": 6, "items": {
                    "type": "object", "properties": {"tool": {"type": "string"}, "arguments": {"type": "object"}}, "required": ["tool"]}}}, "required": ["steps"]}}]

    def call(self, name, arguments):
        self.called.append((name, arguments))
        return self.reports.get(name, f"{name} done."), False

    def close(self):
        self.closed = True


def texts(events):
    return [e["event"]["delta"]["text"] for e in events if e.get("type") == "stream_event" and e["event"].get("delta", {}).get("type") == "text_delta"]


def started(events):
    return [e["event"]["content_block"]["name"] for e in events if e.get("type") == "stream_event" and e["event"]["type"] == "content_block_start"]


class TestTheLiveLine(unittest.TestCase):
    def session(self, service, frame=None, model="gemini-live-1"):
        self.helper = Helper()
        session = gemini_live.LiveGemini(None, model, "You are JARVIS.", "s1", "KEY-123", helper=lambda: self.helper, frame=frame, connect=service.connect)
        self.addCleanup(session.close)
        return session

    def test_one_line_is_opened_with_jarvis_instructions_and_tools_and_kept_for_the_talk(self):
        service = Service(lambda l: says(l, "Four", "."), lambda l: says(l, "Forty."))
        session = self.session(service)
        first = list(session.events("[spoken] two plus two"))
        self.assertEqual(texts(first), ["Four", "."], "said as it comes, from the service's written record of its voice")
        self.assertEqual(first[-1], {"type": "result", "is_error": False, "result": "Four.", "usage": {"input": 900, "cached": 700, "output": 12}})
        self.assertEqual(list(session.events("[spoken] times ten"))[-1]["result"], "Forty.")
        self.assertEqual(len(service.lines), 1, "one line for the whole talk")
        setup = service.got[0]["setup"]
        self.assertEqual(setup["model"], "models/gemini-live-1")
        self.assertEqual(setup["systemInstruction"], {"parts": [{"text": "You are JARVIS."}]})
        declared = setup["tools"][0]["functionDeclarations"]
        self.assertEqual([d["name"] for d in declared], ["click_control", "do_steps"])
        self.assertTrue(all(d["behavior"] == "BLOCKING" for d in declared), "each tool's report is waited for")
        self.assertEqual(declared[1]["parameters"]["properties"]["steps"]["items"]["properties"]["tool"], {"type": "string"})
        self.assertNotIn("maxItems", json.dumps(declared), "only what the service is known to take")
        said = [m["realtimeInput"]["text"] for m in service.got if "text" in m.get("realtimeInput", {})]
        self.assertEqual(said, ["[spoken] two plus two", "[spoken] times ten"], "it remembers the talk itself")
        self.assertTrue(service.addresses[0].endswith("?key=KEY-123"))

    def test_tools_are_run_by_jarvis_helper_and_their_reports_sent_back(self):
        service = Service(lambda l: calls(l, ("click_control", {"name": "Compose"}), ("click_control", {"name": "Send"})))
        service.after = [lambda l: says(l, "Sent.")]
        session = self.session(service)
        self.helper.reports["click_control"] = 'Pressed "Compose".'
        events = list(session.events("[typed] write and send it"))
        self.assertEqual(started(events), ["mcp__jarvis__click_control", "mcp__jarvis__click_control"])
        self.assertEqual(self.helper.called, [("click_control", {"name": "Compose"}), ("click_control", {"name": "Send"})])
        back = next(m["toolResponse"]["functionResponses"] for m in service.got if "toolResponse" in m)
        self.assertEqual(back, [{"id": "c0", "name": "click_control", "response": {"result": 'Pressed "Compose".'}},
                                {"id": "c1", "name": "click_control", "response": {"result": 'Pressed "Compose".'}}])
        self.assertEqual(events[-1]["result"], "Sent.")

    def test_pictures_go_only_when_live_mode_has_one_before_the_request_and_after_each_thing_done(self):
        frames = [b"\x89PNG-one", None, b"\x89PNG-two"]
        service = Service(lambda l: calls(l, ("click_control", {"name": "Next"})), lambda l: says(l, "Hello."))
        service.after = [lambda l: says(l, "Done.")]
        session = self.session(service, frame=lambda: frames.pop(0) if frames else None)
        list(session.events("[spoken] click next"))
        kinds = ["video" if "video" in m.get("realtimeInput", {}) else "text" if "realtimeInput" in m else "tools" if "toolResponse" in m else "setup" for m in service.got]
        self.assertEqual(kinds, ["setup", "video", "text", "tools"], "a picture first; none after the tool, since nothing new was to be shown")
        list(session.events("[spoken] hello"))
        self.assertEqual([m["realtimeInput"]["video"]["mimeType"] for m in service.got if "video" in m.get("realtimeInput", {})], ["image/png", "image/png"])
        unseen = Service()
        list(self.session(unseen, frame=None).events("[typed] hi"))
        self.assertFalse([m for m in unseen.got if "video" in m.get("realtimeInput", {})], "with live mode off it sees nothing")

    def test_a_service_that_only_answers_in_text_is_asked_that_way(self):
        def text_only(line):
            line.say({"serverContent": {"modelTurn": {"parts": [{"text": "thinking about it", "thought": True}, {"text": "Four."}]}}})
            line.say({"serverContent": {"turnComplete": True}})

        service = Service(text_only, accept=("TEXT",))
        session = self.session(service)
        self.assertEqual(list(session.events("[typed] two plus two"))[-1]["result"], "Four.")
        self.assertEqual(session.modes, ["TEXT"])
        self.assertNotIn("outputAudioTranscription", service.got[-2].get("setup", {}))

    def test_a_line_left_idle_or_closed_by_the_service_is_opened_afresh_with_the_talk_so_far(self):
        service = Service(lambda l: says(l, "Four."), lambda l: says(l, "Forty."), lambda l: says(l, "Four hundred."))
        session = self.session(service)
        list(session.events("[spoken] two plus two"))
        session.spoke_at -= gemini_live.IDLE + 5            # (the service would have closed it by now)
        list(session.events("[spoken] times ten"))
        self.assertEqual(len(service.lines), 2)
        again = [m["realtimeInput"]["text"] for m in service.lines[1].sent if "text" in m.get("realtimeInput", {})][0]
        self.assertIn("User: [spoken] two plus two", again)
        self.assertIn("You: Four.", again)
        self.assertTrue(again.endswith("[spoken] times ten"))
        service.lines[1].open = False                       # (closed from the other side meanwhile)
        self.assertEqual(list(session.events("[spoken] times ten again"))[-1]["result"], "Four hundred.")
        self.assertEqual(len(service.lines), 3)

    def test_trouble_is_said_in_plain_words_and_never_with_the_key(self):
        def refuse(address):
            raise OSError("403 PERMISSION_DENIED for key KEY-123")

        session = gemini_live.LiveGemini(None, "gemini-live-1", "x", "s", "KEY-123", connect=refuse)
        result = list(session.events("[typed] hi"))[-1]
        self.assertTrue(result["is_error"])
        self.assertIn("did not accept the key", result["result"])
        self.assertNotIn("KEY-123", result["result"])
        service = Service(lambda l: l.inbox.put(wsclient.Closed(1011, "RESOURCE_EXHAUSTED: quota")))
        result = list(self.session(service).events("[typed] hi"))[-1]
        self.assertIn("allowance", result["result"])
        silent = Service(lambda l: None)
        session = self.session(silent)
        real, gemini_live.QUIET = gemini_live.QUIET, 0.2
        self.addCleanup(setattr, gemini_live, "QUIET", real)
        result = list(session.events("[typed] hi"))[-1]
        self.assertIn("stopped answering", result["result"])
        self.assertIsNone(session.line, "and the line is let go")

    def test_a_stop_in_the_middle_of_several_tools_runs_no_more_of_them(self):
        service = Service(lambda l: calls(l, ("click_control", {"name": "One"}), ("click_control", {"name": "Two"}), ("click_control", {"name": "Three"})))
        session = self.session(service)
        helper = self.helper
        real = helper.call
        helper.call = lambda name, args: (real(name, args), session.close())[0]        # (the owner says stop while the first is at work)
        events = list(session.events("[spoken] press all three"))
        self.assertEqual(helper.called, [("click_control", {"name": "One"})])
        self.assertFalse([m for m in service.got if "toolResponse" in m], "and nothing more is said to the service")
        self.assertFalse([e for e in events if e.get("type") == "result"], "a stopped answer ends without a word")

    def test_a_line_that_ended_while_a_tool_waited_says_it_was_done(self):
        service = Service(lambda l: calls(l, ("click_control", {"name": "Send"})))
        session = self.session(service)
        helper = self.helper
        real = helper.call
        helper.call = lambda name, args: (real(name, args), setattr(service.lines[0], "open", False))[0]
        result = list(session.events("[spoken] send it"))[-1]
        self.assertTrue(result["is_error"])
        self.assertIn("was carried out", result["result"])

    def test_closing_ends_the_line_and_the_helper(self):
        service = Service()
        session = self.session(service)
        list(session.events("[typed] hi"))
        session.close()
        self.assertFalse(service.lines[0].open)
        self.assertTrue(self.helper.closed)
        self.assertEqual(list(session.events("[typed] more")), [])

    def test_which_models_are_live_ones(self):
        for model, live in (("gemini-live-1", True), ("models/gemini-4-live", True), ("gemini-live-duplex-1", False), ("gemini-3.5-flash-lite", False),
                            ("gemini-transcribe-live-1", False), ("gemini-4-live-translate", False), ("", False)):
            self.assertEqual(gemini_live.is_live(model), live, model)


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------------------------------------------- in the assistant
from jcc import assistant          # noqa: E402
from tests.fake_google import KEY          # noqa: E402
from tests.test_gemini import GeminiCase          # noqa: E402


class TestALiveModelInTalk(GeminiCase):
    LIVE = "gemini:gemini-live-1"

    def setUp(self):
        super().setUp()
        trial = mock.patch.dict("os.environ", {"JCC_GEMINI_LIVE": "1"})
        trial.start()
        self.addCleanup(trial.stop)

    def test_live_models_are_offered_only_to_someone_who_asked_to_try_them(self):
        from jcc import providers
        self.assertIn("gemini-live-1", providers.models(self.cfg, "gemini", refresh=True))
        with mock.patch.dict("os.environ", {"JCC_GEMINI_LIVE": ""}):
            self.assertNotIn("gemini-live-1", providers.models(self.cfg, "gemini", refresh=True))

    def talk_live(self, service):
        agent = self.talk()
        agent.live_connect = service.connect
        return agent

    def test_a_live_model_answers_over_its_open_line_with_jarvis_own_tools_and_gate(self):
        def presses(line):
            calls(line, ("set_timer", {"duration": "5 minutes"}))

        service = Service(presses, lambda l: says(l, "Still here."))
        service.after = [lambda l: says(l, "Timer ", "set.")]
        agent = self.talk_live(service)
        info, since = self.ask(agent, "set a timer for five minutes please and tell me", model=self.LIVE)
        events = self.finish(agent, since)
        self.assertEqual([e["text"] for e in events if e["k"] == "done"][-1], "Timer set.")
        self.assertEqual(len(self.boxes), 1, "the tools helper every AI uses")
        self.assertIn("set_timer", [d["name"] for d in service.got[0]["setup"]["tools"][0]["functionDeclarations"]])
        self.assertTrue(service.addresses[0].endswith("?key=" + KEY))
        info2, since = self.ask(agent, "are you still there my friend", info["chat"], model=self.LIVE)
        self.assertEqual([e["text"] for e in self.finish(agent, since) if e["k"] == "done"][-1], "Still here.")
        self.assertEqual(len(service.lines), 1, "the same line for the next request")

    def test_it_is_shown_the_window_only_in_live_mode_and_only_for_a_request_about_it(self):
        from tests.test_liveview import Screen
        service = Service()
        agent = self.talk_live(service)
        screen = Screen()
        agent.liveview = screen.watch()
        self.addCleanup(agent.liveview.stop)
        grabbed = []
        with mock.patch("jcc.screens.window_box", lambda handle: (0, 0, 800, 600)), \
                mock.patch("jcc.screens.grab", lambda *box: (grabbed.append(box), (800, 600, b"\x89PNG-window"))[1]):
            info, since = self.ask(agent, "click the first link on this page for me", model=self.LIVE)
            self.finish(agent, since)
            self.assertEqual(grabbed, [], "live mode is off: no picture is taken")
            assistant.configure(self.cfg, {"live": True})
            agent.liveview.look()
            info, since = self.ask(agent, "what is the capital of France by the way", info["chat"], model=self.LIVE)
            self.finish(agent, since)
            self.assertEqual(grabbed, [], "not about the window: no picture")
            info, since = self.ask(agent, "now click the first link on this page", info["chat"], model=self.LIVE)
            self.finish(agent, since)
            pictures = [m for m in service.got if "video" in m.get("realtimeInput", {})]
            self.assertEqual(len(pictures), 1)
            self.assertEqual(grabbed, [(0, 0, 800, 600, 1024)])
            # A private window comes to the front: no picture of it, and none of what was in front before it either.
            screen.window, screen.picture = (9, "Sign in - Your Bank - Google Chrome", "chrome"), b"b"
            info, since = self.ask(agent, "click the first link on this page once more", info["chat"], model=self.LIVE)
            self.finish(agent, since)
            self.assertEqual(len([m for m in service.got if "video" in m.get("realtimeInput", {})]), 1)
            # ...and one that turns private while the picture is being taken is not sent.
            screen.window, screen.picture = (7, "Inbox - Gmail - Google Chrome", "chrome"), b"c"
            turned = lambda *box: (setattr(screen, "window", (9, "Sign in - Your Bank - Google Chrome", "chrome")), (800, 600, b"\x89PNG-bank"))[1]
            with mock.patch("jcc.screens.grab", turned):
                info, since = self.ask(agent, "and click the second link on this page", info["chat"], model=self.LIVE)
                self.finish(agent, since)
            self.assertEqual(len([m for m in service.got if "video" in m.get("realtimeInput", {})]), 1)
        from jcc.chats import Chats
        self.assertTrue(Chats(self.cfg).get(info["chat"]).get("careful"), "the chat has seen the screen: careful from here on")
