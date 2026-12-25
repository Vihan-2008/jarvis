"""JARVIS's window belongs to the account that runs JARVIS, on every system."""
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from jcc import desktop, gui, peer, update_helper

# A second account is only used on GitHub's own machines, which are thrown away after the run.
SECOND = os.environ.get("GITHUB_ACTIONS") == "true" and os.name != "nt" and shutil.which("sudo") and shutil.which("curl")


class TestTheOwnersWindow(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="jcc-account-"))
        self.addCleanup(shutil.rmtree, self.home, True)
        self.state = mock.Mock(token="made-up-token", cfg=mock.Mock(state_dir=self.home))
        self.server = gui.listener(0, None)
        self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = gui.make_handler(self.state, self.port)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        def page(handler, bar=False):                 # (what is on it does not matter here, only who gets it)
            handler._send(200, b"<title>JARVIS</title> made-up-token", "text/html; charset=utf-8")
        change = mock.patch.object(self.server.RequestHandlerClass, "_page", page)
        change.start()
        self.addCleanup(change.stop)

    def get(self, path="/"):
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{self.port}{path}", timeout=20) as answer:
                return answer.status, answer.read()
        except urllib.error.HTTPError as answer:
            return answer.code, answer.read()

    def test_its_owner_gets_it_every_time(self):
        for path in ("/", "/index.html", "/bar") * 8:
            self.assertEqual(self.get(path)[0], 200, path)

    def test_many_at_once(self):
        got = []
        workers = [threading.Thread(target=lambda: got.append(self.get()[0])) for _ in range(24)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join()
        self.assertEqual(got, [200] * 24)

    def test_it_is_quick(self):
        began = time.perf_counter()
        for _ in range(10):
            self.get()
        each = (time.perf_counter() - began) / 10
        print(f"\n[one page: {each * 1000:.0f} ms]", end="", flush=True)
        self.assertLess(each, 0.5)

    def test_when_the_account_cannot_be_told_it_is_kept_back(self):
        for answer in (None, False):
            with mock.patch.object(peer, "same_user", lambda *_: answer):
                for path in ("/", "/index.html", "/bar"):
                    status, body = self.get(path)
                    self.assertEqual(status, 403, (answer, path))
                    self.assertNotIn(b"made-up-token", body)

    def test_starting_and_updating_still_find_it(self):
        with mock.patch.object(desktop, "URL", f"http://127.0.0.1:{self.port}/"):
            for _ in range(5):
                self.assertTrue(desktop.ready())
        self.assertTrue(update_helper.answering(self.port))

    @unittest.skipUnless(SECOND, "needs a second account: only on GitHub's machines")
    def test_another_account_does_not_get_it(self):
        for path in ("/", "/index.html", "/bar"):
            ours, theirs = (subprocess.run([*who, "curl", "-s", "--noproxy", "*", "-w", "\n%{http_code}", f"http://127.0.0.1:{self.port}{path}"], capture_output=True, text=True, timeout=60, cwd="/")
                            for who in ([], ["sudo", "-n", "-u", "nobody"]))
            self.assertTrue(ours.stdout.endswith("200"), (ours.stdout, ours.stderr))
            self.assertTrue(theirs.stdout.endswith("403"), (path, theirs.stdout[-60:], theirs.stderr))
            self.assertNotIn("made-up-token", theirs.stdout)


class TestWhoIsAtTheOtherEnd(unittest.TestCase):
    def test_both_ends_of_an_own_connection(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            port = server.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port)) as line:
                mine = line.getsockname()[1]
                there, _ = server.accept()
                with there:
                    self.assertIs(peer.same_user(mine, port), True)
                    self.assertIs(peer.answered_by_me(mine, port), True)

    def test_the_list_a_mac_gives(self):
        """Made up, as macOS lays it out: a head, then for each connection its addresses, its connection and its socket."""
        def one(near, far, uid, where=bytes((127, 0, 0, 1))):
            ends = bytearray(104)
            struct.pack_into("=II", ends, 0, 104, 0x10)
            struct.pack_into("!HH", ends, 16, far, near)
            ends[60:64] = ends[76:80] = where
            sock = bytearray(100)
            struct.pack_into("=II", sock, 0, 100, 1)
            struct.pack_into("=I", sock, 64, uid)
            return bytes(ends) + bytes(sock) + bytes(4)
        head = struct.pack("=IIQQ", 24, 3, 1, 1)
        data = head + one(50000, 8765, 502, bytes((10, 0, 0, 5))) + one(8765, 50000, 501) + one(50000, 8765, 503) + head
        self.assertEqual(peer._uid_in_list(data, 50000, 8765), 503)
        self.assertEqual(peer._uid_in_list(data, 8765, 50000), 501)
        self.assertIsNone(peer._uid_in_list(data, 50001, 8765))
        self.assertIsNone(peer._uid_in_list(head + head, 50000, 8765))
        self.assertIsNone(peer._uid_in_list(bytes(4), 50000, 8765), "no list was given")
        everywhere, here = one(8765, 0, 502, bytes(4)), one(8765, 0, 501)
        with mock.patch.object(peer.sys, "platform", "darwin"):
            for rows, uid in ((here, 501), (everywhere + here, 501), (everywhere, 502), (b"", None)):
                with mock.patch.object(peer, "_mac_list", lambda rows=rows: head + one(50000, 8765, 503) + rows + head):
                    self.assertEqual(peer._listening(8765), uid)

    @unittest.skipUnless(sys.platform == "darwin", "macOS only")
    def test_both_ways_a_mac_can_tell(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            port = server.getsockname()[1]
            with socket.create_connection(("127.0.0.1", port)) as line:
                mine = line.getsockname()[1]
                there, _ = server.accept()
                with there:
                    self.assertEqual(peer._uid_mac(mine, port), os.getuid())
                    self.assertIs(peer._mine_by_lsof(mine, port), True)
                    with mock.patch.object(peer, "_uid_mac", lambda *_: None):       # (a macOS that changed its list)
                        self.assertIs(peer.same_user(mine, port), True)

    def test_one_that_is_not_there_is_never_called_ours(self):
        self.assertIsNot(peer.same_user(1, 2), True)

    @unittest.skipUnless(SECOND, "needs a second account: only on GitHub's machines")
    def test_a_listener_of_another_account_is_not_ours(self):
        with socket.create_server(("127.0.0.1", 0)) as probe:
            port = probe.getsockname()[1]
        code = ("import http.server\nclass H(http.server.BaseHTTPRequestHandler):\n def do_GET(s):\n  s.send_response(200); s.end_headers(); s.wfile.write(b'<title>JARVIS</title>')\n"
                f"http.server.ThreadingHTTPServer(('127.0.0.1',{port}),H).serve_forever()")
        python = "/usr/bin/python3"
        other = subprocess.Popen(["sudo", "-n", "-u", "nobody", python, "-c", code], cwd="/")
        self.addCleanup(lambda: subprocess.run(["sudo", "-n", "pkill", "-u", "nobody", "-f", "http.server"], check=False))
        self.addCleanup(other.terminate)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                time.sleep(0.1)
        with mock.patch.object(desktop, "URL", f"http://127.0.0.1:{port}/"):
            for _ in range(20):
                self.assertFalse(desktop.ready())


if __name__ == "__main__":
    unittest.main()
