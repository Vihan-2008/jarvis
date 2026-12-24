"""A message that cannot be started, an answer nothing writes any more, and an AI on this computer after a restart."""
import os
import time
from unittest import mock

from jcc import assistant, engine, live, providers, receipts
from jcc.chats import Chats
from tests.test_assistant_voice import AssistantCase, FakeClaude
from tests.test_brain import FakeHelper
from tests.test_gui import GuiTestCase


class TestNotSent(AssistantCase):
    def agent(self, popen=None):
        agent = assistant.Assistant(self.cfg, 1234, popen or (lambda argv, **kw: FakeClaude([])), exe="claude", act=lambda *a: None)
        agent.apps.refresh_soon = lambda: None
        agent.look = lambda: ""
        self.agents.append(agent)
        return agent

    def over(self, agent, cid):
        until = time.time() + 10
        while agent.turns and time.time() < until:
            time.sleep(0.02)
        self.assertEqual(agent.turns, {})
        return Chats(self.cfg).get(cid)["messages"]

    def test_nothing_of_it_stays_in_the_chat_and_why_is_said(self):
        agent = self.agent()
        chats = Chats(self.cfg)
        cid = chats.create("Plans")["id"]
        chats.update(cid, message={"role": "user", "content": "earlier", "receipt": receipts.new_id()})
        with mock.patch.object(agent, "_compose", side_effect=PermissionError("access is denied")), self.assertRaisesRegex(ValueError, "could not be sent.*access is denied"):
            agent.say("tell me about bridges", cid)
        self.assertEqual([m["content"] for m in chats.get(cid)["messages"]], ["earlier"])
        self.assertEqual(agent.turns, {}, "the chat is free for the next message")
        with mock.patch.object(agent, "_compose", side_effect=KeyError("x")), self.assertRaises(ValueError):
            agent.say("tell me about bridges")
        self.assertEqual([c["id"] for c in chats.list()], [cid], "a chat made only for it is gone too")

    def test_an_ai_that_may_not_start_is_told_in_the_chat(self):
        def blocked(argv, **kw):
            raise PermissionError("blocked by policy")
        agent = self.agent(blocked)
        said = self.over(agent, agent.say("tell me about bridges")["chat"])[-1]
        self.assertEqual((said["role"], said["status"]), ("assistant", "failed"))
        self.assertIn("could not be started", said["content"]); self.assertNotIn("policy", said["content"], "never the system's own words")

    def test_an_answer_that_breaks_down_ends(self):
        agent = self.agent()
        with mock.patch.object(live, "Feed", side_effect=PermissionError("access is denied")):
            said = self.over(agent, agent.say("tell me about bridges")["chat"])[-1]
        self.assertEqual(said["status"], "failed"); self.assertIn("access is denied", said["content"])

    def test_an_answer_nothing_writes_any_more_is_ended(self):
        agent, chats, rid = self.agent(), Chats(self.cfg), receipts.new_id()
        cid = chats.create("Plans")["id"]
        chats.update(cid, message={"role": "user", "content": "tell me about bridges", "receipt": rid})
        chats.update(cid, message={"role": "assistant", "content": "", "receipt": rid, "status": "running", "fast": True})
        self.assertIsNone(agent.settle(cid), "it may only just have begun")
        with mock.patch.object(assistant.time, "time", lambda now=time.time() + 120: now):
            agent.turns[cid] = mock.Mock(id=rid)
            self.assertIsNone(agent.settle(cid), "one that is being written is left alone")
            agent.turns.clear()
            self.assertEqual(agent.settle(cid)["chat"]["messages"][-1]["status"], "failed")
        self.assertIsNone(agent.settle(cid, rid), "ended once")

    def test_an_answer_that_ends_while_it_is_looked_at_is_kept(self):
        agent, chats, rid = self.agent(), Chats(self.cfg), receipts.new_id()
        cid = chats.create("Plans")["id"]
        chats.update(cid, message={"role": "assistant", "content": "", "receipt": rid, "status": "running", "fast": True})
        agent.turns[cid], read = mock.Mock(id=rid), Chats.get

        def ends(self_, one):                        # it is written and over just after the chat was read
            got = read(self_, one)
            if agent.turns:
                agent.turns.clear()
                chats.update(cid, message={"role": "assistant", "content": "A bridge carries a road.", "receipt": rid, "status": "done"})
            return got
        with mock.patch.object(Chats, "get", ends):
            self.assertIsNone(agent.settle(cid, rid))
        self.assertEqual(chats.get(cid)["messages"][-1]["content"], "A bridge carries a road.")


class TestStopAndSend(GuiTestCase):
    def test_stop_ends_one_that_no_job_stands_behind_and_gives_its_words_back(self):
        chats, rid = Chats(self.state.cfg), receipts.new_id()
        cid = chats.create("Plans")["id"]
        chats.update(cid, message={"role": "user", "content": "tell me about bridges", "receipt": rid})
        chats.update(cid, message={"role": "assistant", "content": "", "receipt": rid, "status": "running", "fast": True})
        status, got = self.req("POST", "/api/job/control", {"id": rid, "action": "pause", "chat": cid})
        self.assertEqual((status, got["words"]), (200, "tell me about bridges"))
        self.assertEqual(chats.get(cid)["messages"][-1]["status"], "cancelled")

    def test_a_coding_message_that_cannot_start_leaves_the_chat_as_it_was(self):
        chats = Chats(self.state.cfg)
        cid = chats.create("New chat")["id"]
        with mock.patch.object(engine.Engine, "process", side_effect=RuntimeError("no room")):
            status, got = self.req("POST", "/api/chat/send", {"id": cid, "text": "build me a page"})
        self.assertEqual(status, 400); self.assertIn("no room", got["error"])
        self.assertEqual(chats.get(cid)["messages"], [])


class TestAfterARestart(AssistantCase):
    def setUp(self):
        super().setUp()
        self.keep = (dict(providers._models), dict(providers._failed), dict(providers._looked), os.environ.pop("JCC_NO_LOCAL_AI", None))
        for kept in (providers._models, providers._failed, providers._looked):
            kept.clear()

    def tearDown(self):
        for kept, before in zip((providers._models, providers._failed, providers._looked), self.keep):
            kept.clear(); kept.update(before)
        if self.keep[3] is not None:
            os.environ["JCC_NO_LOCAL_AI"] = self.keep[3]
        super().tearDown()

    def test_ollama_as_the_only_ai_answers_the_first_request(self):
        asked = []

        def opened(cfg, ident, path, *a, **k):
            asked.append(ident)
            if ident != "ollama":
                raise providers.ProviderError("not running")
            return mock.MagicMock(__enter__=lambda s: mock.Mock(read=lambda n: b'{"data": [{"id": "qwen2.5:7b"}]}'))

        def stream(cfg, ident, model, messages, **_):
            yield {"text": f"Hello from {ident}."}
            yield {"done": "stop", "usage": {}}
        with mock.patch.object(providers, "installed", lambda ident, *a, **k: ident in ("ollama", "lmstudio")), mock.patch.object(providers, "_open", opened):
            agent = assistant.Assistant(self.cfg, 1234, mock.Mock(side_effect=FileNotFoundError("no Claude here")), exe="claude", act=lambda *a: None)
            self.agents.append(agent)
            agent.brains, agent.stream, agent.look = lambda: {"claude": "off", "chatgpt": False}, stream, lambda: ""
            agent.tool_helper = FakeHelper
            cid = agent.say("tell me about bridges")["chat"]
            until = time.time() + 10
            while agent.turns and time.time() < until:
                time.sleep(0.02)
            self.assertEqual(Chats(self.cfg).get(cid)["messages"][-1]["content"], "Hello from ollama.")
            providers.look_here(self.cfg)
        self.assertEqual(sorted(one for one in asked if providers.CATALOG[one].get("local")), ["lmstudio", "ollama"], "one that did not answer is not asked again at once")

    def test_one_that_is_not_here_or_was_switched_off_is_not_asked(self):
        with mock.patch.object(providers, "installed", lambda ident, *a, **k: ident == "ollama"), mock.patch.object(providers, "settings", lambda cfg: {"ollama": {"off": True}}), \
                mock.patch.object(providers, "_open", side_effect=AssertionError("asked")):
            providers.look_here(self.cfg)
