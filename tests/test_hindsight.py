"""Hindsight memory (jcc/hindsight.py): connecting to the owner's own server, saving in the background, searching, and what is never sent."""
import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jcc import config, connections, hindsight, policy, secrets, voice_tools
from tests.helpers import EngineTestCase
from tests.test_gui import GuiTestCase

KEY = "hs_test_NotARealKey_0123456789abcdef"


class FakeHindsight(BaseHTTPRequestHandler):
    """Just enough of Hindsight's API (v1, checked against a real 1.3.1 server) for these tests."""
    banks: dict = {}
    saved: list = []
    seen_auth: list = []

    def log_message(self, *args):
        pass

    def _reply(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _authorised(self):
        self.seen_auth.append(self.headers.get("Authorization"))
        if self.headers.get("Authorization") != "Bearer " + KEY:
            self._reply(401, {"detail": "unauthorised"})
            return False
        return True

    def _body(self):
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

    def do_GET(self):
        if not self._authorised():
            return
        if self.path.startswith("/v1/default/banks?"):
            return self._reply(200, {"banks": [{"bank_id": b} for b in self.banks], "total": len(self.banks)})
        parts = self.path.split("/")
        if len(parts) == 6 and parts[5] == "stats":
            if parts[4] not in self.banks:
                return self._reply(404, {"detail": "Bank not found"})
            return self._reply(200, {"bank_id": parts[4], "total_nodes": len(self.saved)})
        self._reply(404, {"detail": "Not Found"})

    def do_PUT(self):
        if not self._authorised():
            return
        bank = self.path.split("/")[4]
        self.banks[bank] = self._body()
        self._reply(200, {"bank_id": bank})

    def do_POST(self):
        if not self._authorised():
            return
        body = self._body()
        if self.path.endswith("/memories/recall"):
            return self._reply(200, {"results": [{"id": "1", "text": "Sam likes the hologram look", "occurred_start": "2026-12-05T01:00:00Z"},
                                                 {"id": "2", "text": "Their home server runs a media library"}]})
        if self.path.endswith("/memories"):
            self.saved.extend(body["items"])
            return self._reply(200, {"success": True})
        self._reply(404, {"detail": "Not Found"})


class TestHindsight(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        FakeHindsight.banks, FakeHindsight.saved, FakeHindsight.seen_auth = {}, [], []
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHindsight)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        hindsight.disconnect(self.cfg)
        super().tearDown()

    def wait_saved(self, count):
        for _ in range(100):
            if len(FakeHindsight.saved) >= count:
                return
            time.sleep(0.05)
        self.fail(f"expected {count} saved memories, got {len(FakeHindsight.saved)}")

    def test_connecting_checks_the_server_makes_the_bank_and_keeps_the_key_out_of_files(self):
        done = hindsight.configure(self.cfg, self.url + "/mcp/", KEY, "sam")
        self.assertTrue(done["enabled"])
        self.assertEqual(done["endpoint"], self.url, "a pasted MCP address is turned into the server's base address")
        self.assertIn("sam", FakeHindsight.banks, "a bank that is not there yet is made")
        self.assertEqual(secrets.get(hindsight.KEY), KEY)
        for path in self.cfg.state_dir.iterdir():
            self.assertNotIn(KEY, path.read_text(encoding="utf-8", errors="ignore"), path.name)
        self.assertTrue(hindsight.check(self.cfg)["ok"])
        row = {item["id"]: item for item in connections.overview(self.cfg)}["hindsight"]
        self.assertEqual((row["state"], row["group"]), ("ok", "memory"))
        self.assertTrue(connections.check(self.cfg, "hindsight")["ok"])

    def test_a_wrong_key_saves_nothing(self):
        with self.assertRaisesRegex(ValueError, "did not accept the API key"):
            hindsight.configure(self.cfg, self.url, "wrong-key-0123456789", "sam")
        with self.assertRaisesRegex(ValueError, "needs an API key"):
            hindsight.configure(self.cfg, self.url, "", "sam")
        self.assertFalse(hindsight.connected(self.cfg))
        self.assertIsNone(secrets.get(hindsight.KEY))

    def test_addresses_and_bank_names_are_checked(self):
        for good in ("http://100.100.1.2:8888", "http://192.168.1.10:8888", "http://localhost:8888", "http://homelab:8888",
                     "http://box.tail1234.ts.net:8888", "https://memory.example.com"):
            hindsight.normalise(good)
        for bad, why in (("http://memory.example.com", "only uses http://"), ("http://8.8.8.8:8888", "only uses http://"),
                         ("ftp://x", "does not look right"), ("", "address first"), ("http://user:pw@10.0.0.2", "Leave names")):
            with self.assertRaisesRegex(ValueError, why):
                hindsight.normalise(bad)
        with self.assertRaisesRegex(ValueError, "Bank names"):
            hindsight.configure(self.cfg, self.url, KEY, "my bank/../x")

    def test_an_empty_key_keeps_the_saved_one_only_for_the_same_server(self):
        hindsight.configure(self.cfg, self.url, KEY, "sam")
        hindsight.configure(self.cfg, self.url, "", "sam", save_chats=False)
        self.assertEqual(secrets.get(hindsight.KEY), KEY)
        self.assertFalse(hindsight.settings(self.cfg)["save_chats"])
        with self.assertRaisesRegex(ValueError, "key again"):
            hindsight.configure(self.cfg, "http://127.0.0.2:9", "", "sam")

    def test_exchanges_are_saved_in_the_background_without_secrets_and_never_from_private_or_careful_chats(self):
        hindsight.configure(self.cfg, self.url, KEY, "sam")
        self.assertFalse(hindsight.save_exchange(self.cfg, "what is in my inbox", "three emails", private=True))
        self.assertFalse(hindsight.save_exchange(self.cfg, "summarise this page", "it says...", careful=True))
        self.assertTrue(hindsight.save_exchange(self.cfg, f"my key is {KEY}, keep it", "I will not repeat it"))
        self.wait_saved(1)
        item = FakeHindsight.saved[0]
        self.assertNotIn(KEY, item["content"])
        self.assertIn("source:jarvis", item["tags"])
        hindsight.options(self.cfg, save_chats=False)
        self.assertFalse(hindsight.save_exchange(self.cfg, "hello there", "hi"))
        self.assertTrue(hindsight.retain(self.cfg, "The user asked JARVIS to remember: tea, no sugar"), "remembering still saves with conversations off")
        self.wait_saved(2)

    def test_recall_returns_short_dated_lines(self):
        hindsight.configure(self.cfg, self.url, KEY, "sam")
        found = hindsight.recall(self.cfg, "what does Sam like")
        self.assertEqual(found.splitlines(), ["- (2026-12-05) Sam likes the hologram look", "- Their home server runs a media library"])

    def test_a_server_that_is_away_never_breaks_saving(self):
        hindsight.configure(self.cfg, self.url, KEY, "sam")
        self.server.shutdown()
        self.server.server_close()
        self.assertTrue(hindsight.retain(self.cfg, "something to keep"))
        for _ in range(100):
            if hindsight.last_status(self.cfg).get("state") == "problem":
                break
            time.sleep(0.05)
        self.assertEqual(hindsight.last_status(self.cfg)["state"], "problem")
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeHindsight)     # (for tearDown, which stops a running one)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def test_disconnect_forgets_the_key_and_settings(self):
        hindsight.configure(self.cfg, self.url, KEY, "sam")
        hindsight.disconnect(self.cfg)
        self.assertFalse(hindsight.connected(self.cfg))
        self.assertIsNone(secrets.get(hindsight.KEY))

    def test_the_recall_tool_is_offered_and_asked_about_only_in_careful_chats(self):
        self.assertIn("recall_memory", {tool["name"] for tool in voice_tools.TOOLS})
        self.assertIn("recall_memory", voice_tools.BRIEF)
        self.assertIn("recall_memory", policy.WITHOUT_PC)


class TestHindsightApi(GuiTestCase):
    def test_the_settings_box_can_read_check_and_refuse_without_the_token(self):
        status, data = self.req("POST", "/api/hindsight", {"action": "status"})
        self.assertEqual((status, data["enabled"], data["has_key"]), (200, False, False))
        self.assertEqual(self.req("POST", "/api/hindsight", {"action": "status"}, token=False)[0], 401)
        self.assertEqual(self.req("POST", "/api/hindsight", {"action": "drop everything"})[0], 400)
        status, data = self.req("POST", "/api/hindsight", {"action": "connect", "endpoint": "http://memory.example.com", "key": "x" * 20})
        self.assertEqual(status, 400)
        self.assertIn("https", data["error"])
        self.assertEqual(self.req("POST", "/api/hindsight", {"action": "check"})[1]["status"], "Not connected.")


if __name__ == "__main__":
    unittest.main()
