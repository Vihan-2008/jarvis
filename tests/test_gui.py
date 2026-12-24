import http.client
import json
import socket
import threading
import time
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jcc import config
from jcc.engine import Engine
from jcc.gui import GuiState, Listener, make_handler
from jcc.lock import watcher_lock
from tests.helpers import FAKE_GEMINI, FAKE_GROQ, EngineTestCase


class GuiTestCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.state = GuiState(config.load(), {
            "transport": self.transport,
            "spawner": lambda argv, cwd, env: self.spawned.append((argv, cwd, env)) or 1})
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.state, 0))
        self.port = self.httpd.server_address[1]
        # rebuild the handler now that the real port is known (Host checks use it)
        self.httpd.RequestHandlerClass = make_handler(self.state, self.port)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def req(self, method, path, body=None, token=True, host=None, ctype="application/json",
            origin=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Host": host or f"127.0.0.1:{self.port}"}
        if token:
            headers["X-JCC-Token"] = self.state.token if token is True else token
        if body is not None:
            headers["Content-Type"] = ctype
        if origin:
            headers["Origin"] = origin
        c.request(method, path, body=json.dumps(body) if body is not None else None,
                  headers=headers)
        r = c.getresponse()
        data = r.read()
        c.close()
        try:
            return r.status, json.loads(data)
        except ValueError:
            return r.status, data.decode()


class TestGuiSecurity(GuiTestCase):
    def test_page_served_with_token_and_csp(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/", headers={"Host": f"127.0.0.1:{self.port}"})
        r = c.getresponse()
        html = r.read().decode()
        self.assertEqual(r.status, 200)
        self.assertIn(self.state.token, html)
        self.assertIn("connect-src 'self'", r.getheader("Content-Security-Policy"))
        c.close()

    def test_api_requires_token(self):
        self.assertEqual(self.req("GET", "/api/state", token=False)[0], 401)
        self.assertEqual(self.req("GET", "/api/state", token="wrong")[0], 401)
        self.assertEqual(self.req("POST", "/api/chat/send", {"text": "help"}, token=False)[0], 401)
        self.assertEqual(self.spawned, [])

    def test_foreign_host_and_origin_rejected(self):
        self.assertEqual(self.req("GET", "/", host="evil.example:80")[0], 403)
        self.assertEqual(self.req("GET", "/api/state", host="evil.example")[0], 403)
        status, _ = self.req("POST", "/api/chat/send", {"text": "/job build an app"},
                             origin="https://evil.example")
        self.assertEqual(status, 403)
        self.assertEqual(self.spawned, [])

    def test_cross_site_preflight_refused(self):
        self.assertEqual(self.req("OPTIONS", "/api/chat/send", token=False)[0], 403)

    def test_non_json_and_oversized_rejected(self):
        self.assertEqual(self.req("POST", "/api/chat/send", {"text": "help"}, ctype="text/plain")[0],
                         415)
        self.assertEqual(self.req("POST", "/api/projects", {"name": "x" * 400_001})[0], 413)


class TestGuiApi(GuiTestCase):
    def test_window_prefs_read_requires_token_and_is_read_only(self):
        from jcc import placement

        placement.set_pref(self.state.cfg, 'jcc-brain', 'opus')
        expected = placement.prefs(self.state.cfg)
        for token in (False, 'wrong'):
            self.assertEqual(self.req('POST', '/api/window', {'prefs': True}, token=token)[0], 401)
        status, result = self.req('POST', '/api/window', {'prefs': True})
        self.assertEqual(status, 200)
        self.assertEqual(result, {'prefs': expected})
        self.assertEqual(result['prefs']['jcc-brain'], 'opus')
        self.assertEqual(placement.prefs(self.state.cfg), expected)

    def test_state_shape_and_no_keys(self):
        self.assertEqual(self.req("POST", "/api/ask", {"text": "help"})[0], 404, "an address the window does not have")
        status, s = self.req("GET", "/api/state")
        self.assertEqual(status, 200)
        for k in ("core", "vault", "watcher", "keys", "agents", "projects", "usage", "recent", "jobs",
                  "approvals", "log"):
            self.assertIn(k, s)
        self.assertEqual(s["keys"]["gemini"], True)
        blob = json.dumps(s)
        self.assertNotIn(FAKE_GEMINI, blob)
        self.assertNotIn(FAKE_GROQ, blob)

    def test_tool_switch_and_guard_still_apply(self):
        engine = Engine(self.state.cfg, **self.state.engine_kw)
        self.addCleanup(engine.close)
        self.assertEqual(engine.process("/job deploy the app to my server").status, "needs_approval")
        self.assertEqual(self.spawned, [])
        _, s = self.req("GET", "/api/state")
        self.assertEqual(len(s["approvals"]), 1)


class TestChatPermissionReminder(GuiTestCase):
    """The user's standard permission reminder must not block a read-only handoff
    sent through the chat, while a real deployment request still needs approval."""

    REMINDER = ("Ask me before deploying, publishing, pushing to Git, spending money, "
                "accessing my screen, or handling secrets.")

    def send(self, text):
        _, chat = self.req("POST", "/api/chats", {"title": "handoff"})
        status, out = self.req("POST", "/api/chat/send",
                               {"id": chat["id"], "text": text, "mode": "auto"})
        self.assertEqual(status, 200)
        return out["messages"][-1]

    def test_handoff_with_reminder_sentence_runs(self):
        last = self.send("Give me a read-only handoff of this project. " + self.REMINDER)
        self.assertNotEqual(last.get("status"), "needs_approval")
        self.assertNotIn("Blocked", str(last.get("content")))

    def test_handoff_with_reminder_on_its_own_line_runs(self):
        last = self.send("Give me a read-only handoff of this project\n\n- " + self.REMINDER)
        self.assertNotEqual(last.get("status"), "needs_approval")
        self.assertNotIn("Blocked", str(last.get("content")))

    def test_deploy_request_with_reminder_needs_approval(self):
        last = self.send("Deploy the latest build to the server.\n" + self.REMINDER)
        self.assertEqual(last.get("status"), "needs_approval")
        self.assertEqual(self.spawned, [])


class TestFirstOpening(GuiTestCase):
    def opened(self) -> dict:
        self.assertEqual(self.req("GET", "/")[0], 200)
        from jcc import placement
        return placement.prefs(self.state.cfg)

    def test_a_list_of_no_chats_still_means_somebody_new(self):
        self.state.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state.cfg.state_dir / "conversation-index.json").write_text("{}", "utf-8")      # (written whenever the chats are listed)
        self.assertEqual(self.opened().get("nv-start-open"), "1")

    def test_somebody_with_chats_is_not_asked_to_set_up_again(self):
        self.state.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state.cfg.state_dir / "conversation-index.json").write_text('{"20261201-101010-ab12": {}}', "utf-8")
        self.assertNotIn("nv-start-open", self.opened())


class TestWatcherLock(EngineTestCase):
    def test_only_one_watcher(self):
        a = watcher_lock(self.state)
        b = watcher_lock(self.state)
        self.assertTrue(a.acquire())
        self.assertFalse(b.acquire())
        a.release()
        self.assertTrue(b.acquire())
        b.release()

    def test_watcher_thread_processes_inbox_and_stops(self):
        from jcc import watcher

        self.note("Inbox.md", "- [ ] help\n")
        old = time.time() - 10
        import os
        os.utime(self.vault / "Inbox.md", (old, old))
        stop = threading.Event()
        lines = []
        t = threading.Thread(target=watcher.run, args=(stop, 0.2, lines.append), daemon=True)
        t.start()
        for _ in range(50):
            if "- [x] help" in (self.vault / "Inbox.md").read_text("utf-8"):
                break
            time.sleep(0.1)
        stop.set()
        t.join(5)
        self.assertIn("- [x] help", (self.vault / "Inbox.md").read_text("utf-8"))
        self.assertFalse(t.is_alive())


if __name__ == "__main__":
    unittest.main()


class TestSeveralAccounts(GuiTestCase):
    def test_accounts_of_one_ai_are_added_chosen_renamed_and_removed(self):
        from jcc import accounts
        with mock.patch.object(accounts, "_program", lambda cfg, ident: ""):          # (no tool is asked, so nothing signs in or out)
            status, row = self.req("POST", "/api/ai-accounts", {"action": "add", "id": "claude", "name": "Work"})
            self.assertEqual((status, row["name"]), (200, "Work"))
            self.assertEqual(self.req("POST", "/api/ai-accounts", {"action": "use", "id": "claude", "account": row["id"]})[0], 200)
            self.assertEqual(self.req("POST", "/api/ai-accounts", {"action": "rename", "id": "claude", "account": row["id"], "name": "Office"})[0], 200)
            claude = self.req("POST", "/api/ai-accounts", {"action": "list"})[1]["ais"]["claude"]
            self.assertEqual([(a["name"], a["in_use"]) for a in claude["accounts"]], [("Main account", False), ("Office", True)])
            self.assertTrue(claude["link"].startswith("https://www.anthropic.com/"))
            self.assertEqual(self.req("POST", "/api/ai-accounts", {"action": "remove", "id": "claude", "account": row["id"]})[0], 200)
            claude = self.req("POST", "/api/ai-accounts", {"action": "list"})[1]["ais"]["claude"]
            self.assertEqual([(a["name"], a["in_use"]) for a in claude["accounts"]], [("Main account", True)])

    def test_a_chat_whose_only_other_account_was_removed_is_still_offered_the_one_that_is_left(self):
        from jcc import accounts
        with mock.patch.object(accounts, "_program", lambda cfg, ident: ""):
            row = self.req("POST", "/api/ai-accounts", {"action": "add", "id": "claude", "name": "Work"})[1]
            with mock.patch.object(self.state.assistant, "accounts_of", lambda chat: {"claude": row["id"]}):
                self.req("POST", "/api/ai-accounts", {"action": "remove", "id": "claude", "account": row["id"]})
                ais = self.req("POST", "/api/ai-accounts", {"action": "chat", "chat": "x"})[1]["ais"]
        self.assertEqual([(a["id"], a["name"], a["here"], [b["name"] for b in a["accounts"]]) for a in ais], [("claude", "Work", False, ["Main account"])])

    def test_what_cannot_be_done_is_refused_in_words_and_never_without_the_window_s_token(self):
        self.assertEqual(self.req("POST", "/api/ai-accounts", {"action": "list"}, token=False)[0], 401)
        for body in ({"action": "add", "id": "openrouter", "name": "Two"}, {"action": "add", "id": "claude", "name": " "}, {"action": "use", "id": "claude", "account": "../x"},
                     {"action": "remove", "id": "claude", "account": ""}, {"action": "nonsense"}):
            status, said = self.req("POST", "/api/ai-accounts", body)
            self.assertEqual(status, 400, body)
            self.assertTrue(said["error"], body)


class TestABusyMoment(unittest.TestCase):
    def test_a_window_opening_while_the_pc_is_busy_gets_every_part_of_its_page(self):
        door = Listener(("127.0.0.1", 0), BaseHTTPRequestHandler)      # nobody is answering yet
        self.addCleanup(door.server_close)
        waiting = []
        self.addCleanup(lambda: [line.close() for line in waiting])
        for _ in range(40):
            waiting.append(socket.create_connection(door.server_address, timeout=3))
        self.assertEqual(len(waiting), 40)
