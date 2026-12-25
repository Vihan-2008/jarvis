"""No internet: said in a moment, never mistaken for a slow answer, and never held against an AI afterwards."""
import os
import socket
import threading
import time
import unittest
from unittest import mock

from jcc import assistant, reach
from tests.test_assistant_voice import AssistantCase
from tests.test_brain import FakeHelper

OFF = {"claude": "ok", "chatgpt": False}


class TestLook(unittest.TestCase):
    def setUp(self):
        clean = {k: v for k, v in os.environ.items() if not k.lower().endswith("_proxy")}
        for patch in (mock.patch.dict(os.environ, clean, clear=True), mock.patch.object(reach, "_another_way", lambda: False)):
            patch.start()
            self.addCleanup(patch.stop)

    def server(self, answer=None):
        listening = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listening.close)
        got = []

        def serve():
            while True:
                try:
                    line, _ = listening.accept()
                except OSError:
                    return
                if answer is not None:
                    got.append(line.recv(500))
                    line.sendall(answer)
                line.close()
        threading.Thread(target=serve, daemon=True).start()
        return listening.getsockname()[1], got

    def test_a_service_that_answers_and_a_name_that_is_not_found(self):
        port, _ = self.server()
        real = socket.getaddrinfo
        names = lambda host, *a, **k: real(host, *a, **k) if host == "127.0.0.1" else (_ for _ in ()).throw(socket.gaierror(11001, "getaddrinfo failed"))      # noqa: E731
        with mock.patch.object(reach.socket, "getaddrinfo", names):
            self.assertEqual(reach.look([f"127.0.0.1:{port}", "nowhere.invalid:443"]), {f"127.0.0.1:{port}": "yes", "nowhere.invalid:443": "no"})

    def test_a_name_that_takes_too_long_to_look_up_is_not_waited_for(self):
        with mock.patch.object(reach.socket, "getaddrinfo", lambda *a, **k: time.sleep(3)):
            begun = time.monotonic()
            self.assertEqual(reach.look(["slow.example:443"], 0.2), {"slow.example:443": "silent"})
            self.assertLess(time.monotonic() - begun, 1.5)

    def test_through_a_proxy_the_way_the_ai_goes(self):
        for answer, found in ((b"HTTP/1.1 200 OK\r\n\r\n", "yes"), (b"HTTP/1.1 502 Bad Gateway\r\n\r\n", "no"), (b"HTTP/1.1 407 Who are you\r\n\r\n", "unknown")):
            port, got = self.server(answer)
            with self.subTest(found), mock.patch.dict(os.environ, {"HTTPS_PROXY": f"http://me:secret@127.0.0.1:{port}"}):
                self.assertEqual(reach.look(["api.example:443"], 3), {"api.example:443": found})
                self.assertTrue(got[0].startswith(b"CONNECT api.example:443 HTTP/1.1\r\n") and b"Proxy-Authorization: Basic " in got[0])
        with mock.patch.dict(os.environ, {"HTTPS_PROXY": "socks5://127.0.0.1:9"}):
            self.assertEqual(reach.look(["api.example:443"]), {"api.example:443": "unknown"})

    def test_a_proxy_only_in_the_settings_leaves_it_open(self):
        with mock.patch.object(reach, "_another_way", lambda: True), mock.patch.object(reach, "_open", lambda *a: ("no", None)):
            self.assertEqual(reach.look(["api.example:443"]), {"api.example:443": "unknown"})

    def test_places(self):
        self.assertEqual([reach.place(a) for a in ("https://api.x.ai/v1", "http://10.0.0.5:8080/v1", "http://127.0.0.1:1234/v1", "http://localhost:1", "", "https://[fd00::1]/v1")],
                         ["api.x.ai:443", "10.0.0.5:8080", "", "", "", "[fd00::1]:443"])


class TestWithoutInternet(AssistantCase):
    def setUp(self):
        super().setUp()
        for name, value in (("FIRST", 0.05), ("AGAIN", 0.02), ("PATIENCE", 0.05)):
            patch = mock.patch.object(reach.Watch, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        kept = mock.patch.dict(os.environ)
        kept.start()
        self.addCleanup(kept.stop)
        os.environ.pop("ANTHROPIC_BASE_URL", None)

    def offline(self, *scripts, found="no", local=()):
        """An assistant whose Claude says nothing, and what is found when its address is asked for."""
        agent = self.make(*scripts)
        agent.brains = lambda: OFF
        agent.asked = []
        agent.found = {"api.anthropic.com:443": found}

        def look(places, patience=1.5):
            agent.asked.append(list(places))
            return {where: agent.found.get(where, "no") for where in places}
        agent.reach = look
        for patch in (mock.patch("jcc.providers.ready", lambda *a, **k: list(local)), mock.patch("jcc.providers.choices", lambda cfg, ident: ["small"]), mock.patch("jcc.providers.look_here", lambda *a, **k: None)):
            patch.start()
            self.addCleanup(patch.stop)
        return agent

    def test_it_is_said_at_once_typed_and_spoken(self):
        for spoken in (False, True):
            with self.subTest(spoken=spoken):
                agent = self.offline([[("hang", 0)]], [[("hang", 0)]])
                self.procs.clear()
                begun = time.monotonic()
                started = agent.say("name a small garden for me", spoken=spoken, model="sonnet")
                last = self.finish(agent, ident=started["id"])[-1]
                self.assertLess(time.monotonic() - begun, 3)
                self.assertEqual(last["status"], "failed")
                self.assertRegex(last["text"], r"^I can't reach Claude\. This \w+ seems to be offline\. Check the internet connection, then ask again\.$")
                self.assertEqual(assistant.Chats(self.cfg).get(started["chat"])["messages"][-1]["model"], "none", "no AI wrote this")
                self.assertEqual(len(self.procs), 1, "Claude's other models are not each tried and waited for")

    def test_nothing_rests_and_the_next_request_is_answered(self):
        agent = self.offline([[("hang", 0)]], [[("text", "Fernhill.")]])
        first = agent.say("name a small garden for me", model="sonnet")
        self.finish(agent, ident=first["id"])
        self.assertEqual((agent.cool, agent.waiting), ({}, []))
        agent.found["api.anthropic.com:443"] = "yes"
        upto = agent.poll(0)["next"]
        second = agent.say("and now", first["chat"], model="sonnet")
        last = self.finish(agent, since=upto, ident=second["id"])[-1]
        self.assertEqual((last["status"], last["text"]), ("done", "Fernhill."))

    def test_a_reason_that_is_not_the_real_one_is_not_passed_on(self):
        agent = self.offline([[("text", "")]])
        with mock.patch.object(assistant.Session, "events", lambda *a: iter([{"type": "result", "is_error": True, "result": "Failed to authenticate: OAuth session expired and could not be refreshed"}])):
            started = agent.say("name a small garden for me", model="sonnet")
            last = self.finish(agent, ident=started["id"])[-1]
        self.assertIn("seems to be offline", last["text"])
        self.assertEqual(agent.cool, {})

    def test_the_ai_on_this_computer_answers_instead(self):
        agent = self.offline([[("hang", 0)]], local=("own",))
        agent.stream = lambda *a, **k: iter([{"text": "Fernhill."}, {"done": "stop", "usage": {}}])
        agent.tool_helper = FakeHelper
        started = agent.say("name a small garden for me", model="sonnet")
        events = self.finish(agent, ident=started["id"])
        self.assertEqual((events[-1]["status"], events[-1]["agent"]), ("done", "own"), events[-1])
        self.assertTrue(any(e["k"] == "notice" and e["text"].startswith("There is no internet, so ") for e in events))

    def test_a_slow_answer_is_waited_for(self):
        for found in ("yes", "unknown"):
            with self.subTest(found):
                agent = self.offline([[("hang", 0)]], found=found)
                self.procs.clear()
                started = agent.say("name a small garden for me", model="sonnet")
                time.sleep(0.6)
                self.assertTrue(agent.poll(0)["busy"])
                self.assertFalse([e for e in agent.poll(0)["events"] if e["k"] == "step"], "nothing is said about the internet")
                self.procs[0].write('{"late": 1}')
                last = self.finish(agent, ident=started["id"])[-1]
                self.assertEqual((last["status"], last["text"]), ("done", "Okay."))

    def test_nothing_coming_back_is_said_and_given_time(self):
        agent = self.offline([[("hang", 0)]], found="silent")
        started = agent.say("name a small garden for me", model="sonnet")
        events = self.finish(agent, ident=started["id"])
        self.assertEqual([e["t"] for e in events if e["k"] == "step"], ["Waiting for the internet"])
        self.assertEqual(sum(1 for asked in agent.asked if asked == ["api.anthropic.com:443"]), 3)
        self.assertIn("seems to be offline", events[-1]["text"])

    def test_an_answer_that_has_begun_is_never_cut_off(self):
        agent = self.offline([[("text", "Fern"), ("hang", 0)]])
        started = agent.say("name a small garden for me", model="sonnet")
        time.sleep(0.5)
        self.assertTrue(agent.poll(0)["busy"])
        self.procs[0].write('{"late": 1}')
        self.assertEqual(self.finish(agent, ident=started["id"])[-1]["status"], "done")

    def test_stop_while_it_waits(self):
        agent = self.offline([[("hang", 0)]], found="yes")
        started = agent.say("name a small garden for me", model="sonnet")
        time.sleep(0.2)
        agent.stop(started["chat"])
        self.assertEqual(self.finish(agent, ident=started["id"])[-1]["status"], "cancelled")
        for thread in [one for one in threading.enumerate() if one.name == "reach-watch"]:
            thread.join(1)
            self.assertFalse(thread.is_alive(), "nothing goes on asking after the address")

    def test_a_request_it_carries_on_with_by_itself_is_not_given_up(self):
        agent = self.offline([[("hang", 0)]])
        turn = assistant.Turn("r", "c", "sonnet", False, None)
        session = mock.Mock(spec=["close"], close=mock.Mock())
        session.spec = ("claude", "sonnet")
        turn.carry = {"steps": ["Reading your calendar"]}
        self.assertIsNone(agent._watch(turn, session))
        turn.carry = {}
        watch = agent._watch(turn, session)
        self.assertTrue(watch.over.wait(2) and watch.lost)


if __name__ == "__main__":
    unittest.main()
