"""Updates (jcc/updates.py): asking GitHub which version is newest, believing only a release signed by JARVIS's maker,
fetching only exactly the signed package, and starting the install helper. GitHub is stood in for: nothing here goes
on the internet, and a test key signs the releases."""
import hashlib
import io
import json
import os
import random
import re
import shutil
import socket
import struct
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

from jcc import config, desktop, ed25519, system, update_helper, updates
from jcc.lock import InstanceLock
from tests.helpers import EngineTestCase
from tests.test_gui import GuiTestCase

SEED = bytes(range(32))                       # a made-up test key (never the real one)
TEST_KEY = ed25519.public_key(SEED)
REPO = updates.repo_name(updates.DEFAULTS["repo"])
REAL_HEAD = updates._head                     # (the tests below stand in for it: nothing goes on the internet)


def release(version: str, files: dict, signed=True, sign_with=SEED, manifest_version=None, body="Fixes and improvements."):
    """A stand-in GitHub: the release's page and every file it holds, by address."""
    manifest = {"app": "JARVIS", "version": manifest_version or version, "tag": "v" + version,
                "files": {name: {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)} for name, data in files.items()}}
    body_bytes = json.dumps(manifest).encode("utf-8")
    base = f"https://github.com/{REPO}/releases/download/v{version}/"
    assets = [{"name": name, "browser_download_url": base + name} for name in files]
    served = {base + name: data for name, data in files.items()}
    if signed:
        assets += [{"name": updates.MANIFEST, "browser_download_url": base + updates.MANIFEST},
                   {"name": updates.SIGNATURE, "browser_download_url": base + updates.SIGNATURE}]
        served[base + updates.MANIFEST] = body_bytes
        served[base + updates.SIGNATURE] = ed25519.sign(sign_with, body_bytes).hex().encode()
    served[f"{updates.API}/repos/{REPO}/releases/latest"] = json.dumps({
        "tag_name": "v" + version, "html_url": f"https://github.com/{REPO}/releases/tag/v{version}", "body": body,
        "published_at": "2026-11-15T10:00:00Z", "assets": assets}).encode()
    return served


class Answer(io.BytesIO):
    """A file as GitHub sends it, from its byte `start` on."""

    def __init__(self, data: bytes, start: int = 0):
        super().__init__(data[start:])
        self.status = 206 if start else 200
        self.headers = {"Content-Length": str(len(data) - start)}
        if start:
            self.headers["Content-Range"] = f"bytes {start}-{len(data) - 1}/{len(data)}"

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class UpdateCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        self.app = Path(tempfile.mkdtemp(prefix="jcc-app-"))
        self.addCleanup(lambda: shutil.rmtree(self.app, ignore_errors=True))
        (self.app / "VERSION").write_text("0.1.3\n", "utf-8")
        (self.app / ".jarvis-files").write_text("VERSION\n", "utf-8")
        self.served, self.asked, self.points = {}, [], {}
        for patch in (mock.patch.object(updates, "ROOT", self.app), mock.patch.object(updates, "PUBLIC_KEY", TEST_KEY),
                      mock.patch.object(updates, "_open", self.open), mock.patch.object(updates, "_head", self.head),
                      mock.patch.object(system, "PLATFORM", "win32")):
            patch.start()
            self.addCleanup(patch.stop)

    def head(self, url):
        """GitHub's "latest release" link, stood in for: where it points."""
        self.asked.append("HEAD " + url)
        return self.points.get(url, "")

    def open(self, url, accept="*/*", timeout=30.0, start=0):
        self.asked.append(url)
        if url not in self.served:
            raise OSError("not reachable")
        return Answer(self.served[url], start)


class TestWhatIsNewest(UpdateCase):
    def test_a_newer_signed_release_is_offered_with_its_package(self):
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK windows", "JARVIS-mac.zip": b"PK mac"})
        found = updates.check(self.cfg)
        self.assertEqual((found["latest"], found["available"], found["signed"], found["problem"]), ("0.1.4", True, True, ""))
        self.assertEqual(found["package"]["name"], "JARVIS-windows.zip", "the package for this system")
        self.assertEqual(found["package"]["sha256"], hashlib.sha256(b"PK windows").hexdigest())
        self.assertEqual(found["notes"], "Fixes and improvements.")
        self.assertTrue(found["page"].startswith(updates.DEFAULTS["repo"] + "/releases/"))
        with mock.patch.object(system, "PLATFORM", "darwin"):
            self.assertEqual(updates.check(self.cfg)["package"]["name"], "JARVIS-mac.zip")

    def test_the_same_or_an_older_version_is_not_offered(self):
        for version in ("0.1.3", "0.1.2", "0.0.9"):
            self.served = release(version, {"JARVIS-windows.zip": b"PK"})
            found = updates.check(self.cfg)
            self.assertEqual((found["available"], found["problem"]), (False, ""), version)
        self.served = release("0.1.10", {"JARVIS-windows.zip": b"PK"})
        self.assertTrue(updates.check(self.cfg)["available"], "0.1.10 is newer than 0.1.3 (numbers, not letters)")

    def test_only_a_release_signed_by_its_maker_is_believed(self):
        cases = {"not signed": dict(signed=False), "signed by someone else": dict(sign_with=bytes(32)),
                 "a list for another version": dict(manifest_version="0.9.9")}
        for why, change in cases.items():
            self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK"}, **change)
            found = updates.check(self.cfg)
            self.assertEqual((found["available"], found["signed"]), (True, False), why)
            self.assertTrue(found["problem"], why)
            self.assertNotIn("package", found, why)
        self.served = release("0.1.4", {"JARVIS-mac.zip": b"PK"})
        self.assertIn("no package for this computer", updates.check(self.cfg)["problem"])

    def test_github_out_of_reach_or_odd_answers_are_said_not_thrown(self):
        self.served = {}
        self.assertIn("could not be reached", updates.check(self.cfg)["problem"])
        self.served = {f"{updates.API}/repos/{REPO}/releases/latest": b"not json"}
        self.assertIn("could not be read", updates.check(self.cfg)["problem"])
        self.served = {f"{updates.API}/repos/{REPO}/releases/latest": json.dumps({"tag_name": "nightly"}).encode()}
        self.assertIn("no version number", updates.check(self.cfg)["problem"])

    def test_a_page_address_from_elsewhere_is_not_shown(self):
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK"})
        url = f"{updates.API}/repos/{REPO}/releases/latest"
        page = json.loads(self.served[url])
        page["html_url"] = "https://evil.example/download"
        self.served[url] = json.dumps(page).encode()
        self.assertEqual(updates.check(self.cfg)["page"], "")

    def test_copies_that_are_updated_another_way_are_left_alone(self):
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK"})
        (self.app / ".deployed.json").write_text("{}", "utf-8")
        self.assertIn("deploy tool", updates.check(self.cfg)["managed"])
        self.assertEqual(self.asked, [], "GitHub was not even asked")
        (self.app / ".deployed.json").unlink()
        (self.app / ".git").mkdir()
        self.assertIn("source code", updates.managed())
        (self.app / ".git").rmdir()
        with mock.patch.object(system, "PLATFORM", "linux"):
            self.assertIn("Linux", updates.managed())
        (self.app / ".jarvis-files").unlink()
        self.assertIn("not installed by the JARVIS installer", updates.managed())

    def test_how_often_and_whether_it_looks(self):
        self.assertTrue(updates.due(self.cfg))
        self.served = release("0.1.3", {"JARVIS-windows.zip": b"PK"})
        updates.check(self.cfg)
        self.assertFalse(updates.due(self.cfg), "it looked just now")
        self.assertTrue(updates.due(self.cfg, now=time.time() + 25 * 3600))
        updates.set_mode(self.cfg, "off")
        self.assertFalse(updates.due(self.cfg, now=time.time() + 99 * 3600))
        with self.assertRaises(updates.UpdateError):
            updates.set_mode(self.cfg, "sometimes")
        self.assertEqual(updates.settings(self.cfg)["mode"], "off")


class TestFetchingAndInstalling(UpdateCase):
    def setUp(self):
        super().setUp()
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK the new version"})
        updates.check(self.cfg)

    def test_the_package_is_kept_only_when_it_matches_the_signed_list_exactly(self):
        found = updates.download(self.cfg)
        path = Path(found["ready"]["path"])
        self.assertEqual(path.read_bytes(), b"PK the new version")
        self.assertEqual(path.parent, self.cfg.state_dir / "updates" / "0.1.4")
        self.assertTrue(updates.ready(self.cfg))
        status = updates.status(self.cfg)
        self.assertEqual((status["current"], status["latest"], status["ready"], status["signed"]), ("0.1.3", "0.1.4", True, True))
        self.assertNotIn("path", json.dumps(status), "the window is not told where files are")

    def test_a_changed_download_is_thrown_away(self):
        url = next(u for u in self.served if u.endswith("JARVIS-windows.zip"))
        for wrong in (b"PK the new versioN", b"PK the new version plus more", b"PK"):
            self.served[url] = wrong
            with self.assertRaises(updates.UpdateError):
                updates.download(self.cfg)
            self.assertFalse(any((self.cfg.state_dir / "updates" / "0.1.4").glob("JARVIS-windows.zip*")), wrong)
            self.assertIsNone(updates.ready(self.cfg))

    def test_what_may_be_installed(self):
        updates.download(self.cfg)
        self.assertTrue(updates.install_at_start(self.cfg), "automatic: at the next start")
        updates.set_mode(self.cfg, "ask")
        self.assertFalse(updates.install_at_start(self.cfg), "ask: only when its owner presses Install")
        updates.set_mode(self.cfg, "auto")
        (self.cfg.state_dir / "update-failed.json").write_text('["0.1.4"]', "utf-8")
        self.assertIsNone(updates.ready(self.cfg), "a version that failed once is not tried by itself again")
        (self.cfg.state_dir / "update-failed.json").unlink()
        (self.app / "VERSION").write_text("0.1.4", "utf-8")
        self.assertIsNone(updates.ready(self.cfg), "already installed")

    def test_the_helper_is_started_from_a_copy_and_on_its_own(self):
        updates.download(self.cfg)
        started = []
        updates.start_install(self.cfg, start="window", popen=lambda argv, **kw: started.append((argv, kw)))
        argv, options = started[0]
        helper = Path(argv[argv.index("-I") + 1])
        self.assertEqual(helper.parent, self.cfg.state_dir / "updates" / "0.1.4", "a copy outside the app's folder")
        self.assertEqual(helper.read_bytes(), (Path(updates.__file__).with_name("update_helper.py")).read_bytes())
        self.assertEqual(argv[argv.index("--version") + 1], "0.1.4")
        self.assertEqual(argv[argv.index("--sha256") + 1], hashlib.sha256(b"PK the new version").hexdigest())
        self.assertEqual(argv[argv.index("--app-dir") + 1], str(self.app))
        self.assertEqual(argv[argv.index("--start") + 1], "window")
        self.assertTrue("creationflags" in options or options.get("start_new_session"), "a program of its own, not tied to JARVIS's window")
        self.assertEqual(updates.status(self.cfg)["installing"]["version"], "0.1.4")

    def test_the_note_that_it_is_installing_never_outlives_the_updater(self):
        updates.download(self.cfg)
        note = lambda version, ago: updates._save(self.cfg, {**updates.read_status(self.cfg), "installing": {"version": version, "at": time.time() - ago}})  # noqa: E731
        shown = lambda: updates.status(self.cfg)["installing"]  # noqa: E731
        note("0.1.4", 1)
        self.assertEqual(shown()["version"], "0.1.4", "an updater that was just started")
        note("0.1.4", 300)
        self.assertIsNone(shown(), "its updater was ended: nothing is being installed")
        turn = update_helper.Turn(self.cfg.state_dir, "0.1.4")
        self.assertTrue(turn.take())
        self.assertEqual(shown()["version"], "0.1.4", "one that still works")
        (self.app / "VERSION").write_text("0.1.4", "utf-8")
        self.assertIsNone(shown(), "the version that runs is the one that was waiting")
        self.assertFalse(updates.status(self.cfg)["available"], "and it is not offered again")
        turn.done()

    def test_opened_while_an_updater_works_it_starts_neither_jarvis_nor_a_second_updater(self):
        updates.download(self.cfg)
        turn = update_helper.Turn(self.cfg.state_dir, "0.1.4")
        self.assertTrue(turn.take())
        asked = []
        with mock.patch.object(desktop, "ready", lambda: False), mock.patch.object(desktop, "_helper", lambda *a, **k: asked.append("helper")), \
                mock.patch.object(desktop.subprocess, "Popen", lambda *a, **k: asked.append("popen")), \
                mock.patch.object(updates, "start_install", lambda cfg, start: asked.append("install")):
            self.assertEqual(desktop.main(background=True), 0)
            self.assertFalse((self.cfg.state_dir / "update-opened").exists(), "started by Windows, not by its owner")
            self.assertEqual(desktop.main(service=True), 3, "its window program hears that an update is being installed")
            self.assertEqual((self.cfg.state_dir / "update-opened").read_text("utf-8"), "window")
            self.assertEqual(desktop.main(listen=True), 0)
            self.assertEqual((self.cfg.state_dir / "update-opened").read_text("utf-8"), "listen")
            self.assertEqual(asked, [])
            turn.done()
            self.assertEqual(desktop.main(background=True), 0)
        self.assertEqual(asked, ["install"], "the updater was ended half-way: the next start installs it again")

    def test_an_update_that_is_in_is_never_told_as_failed(self):
        def told(version):
            (self.cfg.state_dir / "update-result.json").write_text(json.dumps({"version": version, "from": "0.1.2", "ok": False, "rolled_back": False,
                                                                               "problem": "JARVIS did not stop.", "at": 5}), "utf-8")
            result = updates.last_result(self.cfg)
            return result["ok"], result["problem"], result["at"]
        self.assertEqual(told("0.1.3"), (True, "", 5), "0.1.3 is what runs: a second updater gave up, the first had finished")
        self.assertEqual(told("0.1.4"), (False, "JARVIS did not stop.", 5))

    def test_a_window_that_was_closed_for_the_update_opens_again(self):
        def kept(value):
            (self.cfg.state_dir / "window-prefs.json").write_text(json.dumps({"nv-installing": value}), "utf-8")
            return updates.pressed_in_window(self.cfg)
        now = time.time() * 1000
        self.assertTrue(kept(json.dumps({"v": "0.1.3", "at": now - 60_000})), "0.1.3 runs, and was just installed from the window")
        for other in (json.dumps({"v": "0.1.4", "at": now}), json.dumps({"v": "0.1.3", "at": now - 900_000}), "null", None, "{", 5, "[]"):
            self.assertFalse(kept(other), other)

    def test_jarvis_installs_a_ready_update_before_it_starts(self):
        updates.download(self.cfg)
        asked = []
        with mock.patch.object(desktop, "ready", lambda: False), mock.patch.object(desktop, "_helper", lambda *a, **k: None), \
                mock.patch.object(desktop.subprocess, "Popen", lambda *a, **k: asked.append(("popen", a))), \
                mock.patch.object(updates, "start_install", lambda cfg, start: asked.append(("install", start))):
            self.assertEqual(desktop.main(background=True), 0)
        self.assertIn(("install", "background"), asked)
        self.assertFalse([a for a in asked if a[0] == "popen" and "gui" in a[1][0]], "the service was not started: the helper does that after installing")

    def test_the_background_loop_checks_and_fetches_by_itself(self):
        (self.cfg.state_dir / "update-status.json").unlink()
        stop = mock.Mock()
        stop.wait = mock.Mock(side_effect=[False, True])
        updates.background(self.cfg, stop, pause=0, first=0)
        self.assertTrue(updates.ready(self.cfg), "checked, and fetched the signed update")


class Line:
    """A real server on this computer whose connection does something else at each try: the steps, in order (the last one
    is repeated). It sends the package from the place that is asked for, after one redirect, as GitHub does."""

    def __init__(self, data: bytes, *steps):
        self.data, self.steps, self.starts, self.open = data, list(steps), [], []
        self.server = socket.create_server(("127.0.0.1", 0))
        self.port = self.server.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                connection, _ = self.server.accept()
            except OSError:
                return
            try:
                self.answer(connection)
            except OSError:
                connection.close()

    def answer(self, connection):
        asked = b""
        while b"\r\n\r\n" not in asked:
            piece = connection.recv(4096)
            if not piece:
                return connection.close()
            asked += piece
        if asked.startswith(b"GET /first"):
            connection.sendall(b"HTTP/1.1 302 Found\r\nLocation: /package\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return connection.close()
        found = re.search(rb"Range: bytes=(\d+)-", asked)
        start = int(found.group(1)) if found else 0
        self.starts.append(start)
        how, much = self.steps.pop(0) if len(self.steps) > 1 else self.steps[0]
        if how == "busy":
            connection.sendall(b"HTTP/1.1 503 Busy\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return connection.close()
        if how == "whole":                                   # (it does not know how to send a part)
            start = 0
        total = len(self.data)
        head = f"HTTP/1.1 206 Part\r\nContent-Range: bytes {start}-{total - 1}/{total}\r\n" if start else "HTTP/1.1 200 OK\r\n"
        connection.sendall((head + f"Content-Length: {total - start}\r\nConnection: close\r\n\r\n").encode())
        connection.sendall(self.data[start:start + much] if much else self.data[start:])
        if how == "stall":
            return self.open.append(connection)              # (the line stays open, and nothing more comes)
        if how == "reset":
            time.sleep(0.05)                                 # (what was sent is read first: a reset throws the rest away)
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh" if os.name == "nt" else "ii", 1, 0))
        connection.close()

    def close(self):
        for one in [self.server, *self.open]:
            one.close()


class TestALineThatBreaks(UpdateCase):
    """The connection breaks while the package comes: it carries on from there, and what is installed is still only the
    whole, signed file."""
    PACKAGE = random.Random(135).randbytes(700_000)

    def setUp(self):
        super().setUp()
        self.served = release("0.1.4", {"JARVIS-windows.zip": self.PACKAGE})
        updates.check(self.cfg)
        self.folder = self.cfg.state_dir / "updates" / "0.1.4"
        self.target = self.folder / "JARVIS-windows.zip"
        self.waited = []

    def line(self, *steps, data=None):
        """From here on the package comes over a real connection that behaves like this."""
        line = Line(self.PACKAGE if data is None else data, *steps)
        self.addCleanup(line.close)

        def open(url, accept="*/*", timeout=30.0, start=0):
            if not url.endswith(".zip"):
                return self.open(url, accept, timeout, start)
            request = urllib.request.Request(f"http://127.0.0.1:{line.port}/first")
            if start:
                request.add_header("Range", f"bytes={start}-")
            return urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=0.6)
        patch = mock.patch.object(updates, "_open", open)
        patch.start()
        self.addCleanup(patch.stop)
        return line

    def pause(self, seconds):
        self.assertFalse(self.target.exists(), "nothing lies where a finished package belongs before all of it is right")
        self.assertIsNone(updates.ready(self.cfg))
        self.waited.append(seconds)

    def fetch(self, **how):
        return updates.download(self.cfg, pause=self.pause, **how)

    def fails(self, **how):
        with self.assertRaises(updates.UpdateError) as told:
            self.fetch(**how)
        self.assertFalse(self.target.exists())
        self.assertIsNone(updates.ready(self.cfg))
        return told.exception

    def parts(self):
        return sorted(p.stat().st_size for p in self.folder.glob("*.part"))

    def test_it_carries_on_where_the_line_broke_however_it_broke(self):
        line = self.line(("cut", 200_000), ("stall", 100_000), ("reset", 50_000), ("busy", 0), ("good", 0))
        self.fetch()
        self.assertEqual(self.target.read_bytes(), self.PACKAGE)
        self.assertTrue(updates.ready(self.cfg))
        self.assertEqual(line.starts[:3], [0, 200_000, 300_000], "nothing that has arrived is fetched twice")
        self.assertGreaterEqual(line.starts[3], 300_000)
        self.assertEqual(line.starts[4], line.starts[3], "a server that is busy costs nothing")
        self.assertEqual(self.parts(), [])
        told = (self.cfg.state_dir / "update.log").read_text("utf-8")
        self.assertIn("broke off at 200000 of 700000 bytes", told, "why a try failed can be read afterwards")

    def test_a_line_that_breaks_far_more_often_than_it_may_fail_in_a_row_still_gets_there(self):
        line = self.line(("cut", 17_000))
        self.fetch()
        self.assertEqual(self.target.read_bytes(), self.PACKAGE)
        self.assertGreater(len(line.starts), 3 * len(updates.PATIENT))
        self.assertEqual(set(self.waited), {updates.PATIENT[0]}, "every try brought something, so the wait stays short")

    def test_a_line_that_is_dead_for_long_keeps_what_there_is_for_the_next_time(self):
        self.line(("cut", 300_000), ("cut", 0))
        with mock.patch.object(updates, "_open", side_effect=[updates._open("x.zip")] + [TimeoutError("timed out")] * 50):
            self.assertIn("tried again later", str(self.fails()))
        self.assertEqual(self.waited, [updates.PATIENT[0], *updates.PATIENT], "longer and longer waits, then it stops")
        self.assertEqual(self.parts(), [300_000])
        line = self.line(("good", 0))
        self.fetch()                                          # (JARVIS was started anew, or ten minutes passed)
        self.assertEqual(line.starts, [300_000])
        self.assertEqual(self.target.read_bytes(), self.PACKAGE)

    def test_who_pressed_install_hears_sooner_that_it_does_not_work(self):
        with mock.patch.object(updates, "_open", side_effect=TimeoutError("timed out")):
            self.fails(pressed=True)
        self.assertEqual(self.waited, list(updates.PRESSED))

    def test_a_server_that_cannot_send_a_part_sends_the_whole_from_the_start(self):
        self.line(("cut", 200_000), ("whole", 0))
        self.fetch()
        self.assertEqual(self.target.read_bytes(), self.PACKAGE)

    def test_a_package_that_changed_between_two_tries_is_never_installed(self):
        other = random.Random(7).randbytes(len(self.PACKAGE))
        self.line(("cut", 200_000))
        self.fails_after_one()
        for changed in (other, other + b"more", other[:-1], other[:100]):
            line = self.line(("good", 0), data=changed)
            self.assertIsInstance(self.fails(), updates.Mismatch)
            self.assertEqual((len(line.starts), self.parts()), (1, []), "thrown away, and not fetched again and again")
            self.assertFalse(updates.unfinished(self.cfg), "not before the next daily look")
            updates.check(self.cfg)
            self.assertTrue(updates.unfinished(self.cfg))
            self.line(("cut", 200_000))
            self.fails_after_one()
        self.line(("good", 0))
        self.fetch()
        self.assertEqual(self.target.read_bytes(), self.PACKAGE)

    def fails_after_one(self):
        """One try, then JARVIS ends: what has arrived stays."""
        with self.assertRaises(updates.UpdateError):
            updates.download(self.cfg, pause=lambda seconds: True)
        self.assertEqual(self.parts(), [200_000])

    def test_a_newly_signed_package_never_continues_the_one_before(self):
        self.line(("cut", 200_000))
        self.fails_after_one()
        new = random.Random(8).randbytes(len(self.PACKAGE))
        self.served = release("0.1.4", {"JARVIS-windows.zip": new})
        updates.check(self.cfg)
        line = self.line(("good", 0), data=new)
        self.fetch()
        self.assertEqual((line.starts, self.target.read_bytes(), self.parts()), ([0], new, []))

    def test_a_part_that_went_wrong_on_the_disk_is_found_out(self):
        self.line(("cut", 200_000))
        self.fails_after_one()
        part = next(self.folder.glob("*.part"))
        part.write_bytes(bytes(200_000))                      # (the computer was switched off while it was written)
        self.line(("good", 0))
        self.assertIsInstance(self.fails(), updates.Mismatch)
        self.fetch()
        self.assertEqual(self.target.read_bytes(), self.PACKAGE)

    def test_two_at_once_fetch_it_once(self):
        line = self.line(("cut", 200_000), ("good", 0))
        went, go = threading.Event(), threading.Event()
        first = threading.Thread(target=lambda: updates.download(self.cfg, pause=lambda s: went.set() or go.wait(20) and None))
        first.start()
        self.assertTrue(went.wait(20))
        self.assertTrue(updates.status(self.cfg)["downloading"])
        second = threading.Thread(target=lambda: updates.download(self.cfg, pressed=True, pause=lambda s: go.set() or time.sleep(0.05)))
        second.start()
        first.join(20)
        second.join(20)
        self.assertEqual(line.starts, [0, 200_000])
        self.assertEqual(self.target.read_bytes(), self.PACKAGE)
        self.assertFalse(updates.status(self.cfg)["downloading"])

    def test_who_pressed_install_does_not_wait_for_ever_for_a_download_that_stands_still(self):
        lock = InstanceLock(self.cfg.state_dir / "update-download.lock")
        self.assertTrue(lock.acquire())
        self.addCleanup(lock.release)
        self.fails(pressed=True)
        self.assertLessEqual(len(self.waited), 61)

    def loop(self, times, stops=()):
        stop, rounds = mock.Mock(), iter([False] * len(times) + [True])
        stop.wait = lambda seconds: next(rounds) if seconds in (0, 0.5) else True in stops
        told, clock = [], iter(times)
        updates.background(self.cfg, stop, pause=0.5, first=0, changed=lambda: told.append(1), look=lambda cfg: False, clock=lambda: next(clock))
        return told

    def test_the_loop_carries_on_ten_minutes_later_not_a_day_later(self):
        with mock.patch.object(updates, "_open", side_effect=self.dead):
            self.loop([0])
        self.assertFalse(updates.ready(self.cfg))
        self.assertFalse(updates.due(self.cfg))
        self.loop([0, 60, updates.PEEK])
        self.assertTrue(updates.ready(self.cfg))
        asked = len(self.asked)
        self.loop([0, updates.PEEK])
        self.assertEqual(len(self.asked), asked, "once it is there, nothing more is asked")

    def dead(self, url, accept="*/*", timeout=30.0, start=0):
        if url.endswith(".zip"):
            raise TimeoutError("timed out")
        return self.open(url, accept, timeout, start)

    def test_the_loop_leaves_a_version_alone_that_failed_or_is_not_to_come_by_itself(self):
        (self.cfg.state_dir / "update-failed.json").write_text('["0.1.4"]', "utf-8")
        self.assertFalse(updates.unfinished(self.cfg))
        (self.cfg.state_dir / "update-failed.json").unlink()
        self.assertTrue(updates.unfinished(self.cfg))
        updates.set_mode(self.cfg, "ask")
        asked = len(self.asked)
        self.loop([0, updates.PEEK])
        self.assertEqual(len(self.asked), asked)


class TestHearingOfANewVersionQuickly(UpdateCase):
    LATEST = f"https://github.com/{REPO}/releases/latest"

    def point_at(self, version):
        self.points[self.LATEST] = f"https://github.com/{REPO}/releases/tag/v{version}"

    def test_the_latest_release_link_tells_the_newest_version(self):
        self.point_at("0.1.4")
        self.assertEqual(updates.peek(self.cfg), "0.1.4")
        self.assertEqual(self.asked, ["HEAD " + self.LATEST], "one small request, and not to GitHub's API")
        for odd in ("", f"https://github.com/{REPO}/releases", f"https://github.com/{REPO}/releases/tag/nightly",
                    f"https://github.com/{REPO}/releases/tag/v0.1.4/../../evil"):
            self.points[self.LATEST] = odd
            self.assertEqual(updates.peek(self.cfg), "", odd)

    def test_the_link_is_read_without_following_it(self):
        import urllib.error
        made = []

        class Shut:
            def open(self, request, timeout=None):
                made.append((request.get_method(), request.full_url))
                raise urllib.error.HTTPError(request.full_url, 302, "Found", {"Location": "https://github.com/x/y/releases/tag/v9.9.9"}, None)
        with mock.patch.object(updates.urllib.request, "build_opener", lambda *handlers: made.append(handlers) or Shut()):
            self.assertEqual(REAL_HEAD("https://github.com/x/y/releases/latest"), "https://github.com/x/y/releases/tag/v9.9.9")
        self.assertEqual(made, [(updates._Stay,), ("HEAD", "https://github.com/x/y/releases/latest")], "redirects are not followed")

        class Gone:
            def open(self, request, timeout=None):
                raise OSError("offline")
        with mock.patch.object(updates.urllib.request, "build_opener", lambda *handlers: Gone()):
            self.assertEqual(REAL_HEAD("https://github.com/x/y/releases/latest"), "")

    def test_news_is_a_version_newer_than_this_copy_and_than_the_one_known(self):
        self.point_at("0.1.3")
        self.assertFalse(updates.news(self.cfg), "the version this copy is")
        self.point_at("0.1.4")
        self.assertTrue(updates.news(self.cfg))
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK"})
        updates.check(self.cfg)
        self.assertFalse(updates.news(self.cfg), "already known, and signed")
        self.points.clear()
        self.assertFalse(updates.news(self.cfg), "GitHub out of reach is no news")

    def test_a_release_still_waiting_for_its_signature_is_looked_at_again(self):
        self.point_at("0.1.4")
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK"}, signed=False)
        found = updates.check(self.cfg)
        self.assertEqual((found["available"], found["signed"]), (True, False))
        self.assertTrue(updates.news(self.cfg), "the signature comes a few minutes after the release")
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK"})
        self.assertTrue(updates.check(self.cfg)["signed"])
        self.assertFalse(updates.news(self.cfg))

    def run_loop(self, rounds, clock, look):
        stop = mock.Mock()
        stop.wait = mock.Mock(side_effect=[False] + [False] * (rounds - 1) + [True])
        told = []
        updates.background(self.cfg, stop, pause=0, first=0, changed=lambda: told.append(1), look=look, clock=clock)
        return told

    def test_the_loop_looks_every_ten_minutes_and_tells_the_window_at_once(self):
        updates.check(self.cfg)                                  # (looked today: only news makes it look again)
        self.served = release("0.1.4", {"JARVIS-windows.zip": b"PK"})
        times, looked = iter([0, 60, 120, updates.PEEK, updates.PEEK + 60]), []
        answers = iter([False, True])
        told = self.run_loop(5, lambda: next(times), lambda cfg: looked.append(1) or next(answers))
        self.assertEqual(len(looked), 2, "at the start, and ten minutes later: not every minute")
        self.assertEqual(told, [1], "the window is told once, when the new version is found")
        self.assertTrue(updates.ready(self.cfg), "and with updates automatic it is fetched straight away")

    def test_the_loop_is_silent_when_updates_are_off_or_come_another_way(self):
        looked = []
        updates.set_mode(self.cfg, "off")
        self.assertEqual(self.run_loop(2, time.time, lambda cfg: looked.append(1) or True), [])
        updates.set_mode(self.cfg, "auto")
        (self.app / ".git").mkdir()
        self.assertEqual(self.run_loop(2, time.time, lambda cfg: looked.append(1) or True), [])
        self.assertEqual((looked, self.asked), ([], []), "nothing was asked of GitHub")


class TestTheWindowsView(GuiTestCase):
    def test_the_window_reads_the_status_and_chooses_how_updates_happen(self):
        status, data = self.req("GET", "/api/updates")
        self.assertEqual(status, 200)
        for key in ("current", "mode", "managed", "available", "ready", "result"):
            self.assertIn(key, data)
        status, data = self.req("POST", "/api/updates", {"action": "mode", "mode": "ask"})
        self.assertEqual((status, data["mode"]), (200, "ask"))
        status, data = self.req("POST", "/api/updates", {"action": "mode", "mode": "whenever"})
        self.assertEqual(status, 400)
        status, data = self.req("POST", "/api/updates", {"action": "explode"})
        self.assertEqual(status, 400)


if __name__ == "__main__":
    unittest.main()


class TestSigningARelease(unittest.TestCase):
    """scripts/sign_release.py: the list it signs is the one JARVIS accepts, and it never signs with a key JARVIS would refuse."""

    def tool(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("sign_release", Path(__file__).resolve().parents[1] / "scripts" / "sign_release.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_a_signed_list_is_accepted_by_jarvis_and_lists_every_package(self):
        tool = self.tool()
        files = {"JARVIS-windows.zip": b"PK win", "JARVIS-mac.zip": b"PK mac"}
        body = tool.manifest_for("0.1.4", files)
        with mock.patch.object(updates, "PUBLIC_KEY", TEST_KEY):
            signature = tool.sign(SEED, body)
            manifest = updates.verified_manifest(body, signature, "0.1.4")
        self.assertEqual(sorted(manifest["files"]), sorted(files))
        self.assertEqual(manifest["files"]["JARVIS-mac.zip"]["sha256"], hashlib.sha256(b"PK mac").hexdigest())

    def test_it_refuses_to_sign_with_a_key_jarvis_does_not_have(self):
        tool = self.tool()
        with mock.patch.object(updates, "PUBLIC_KEY", TEST_KEY), self.assertRaises(SystemExit):
            tool.sign(bytes(32), tool.manifest_for("0.1.4", {"JARVIS-mac.zip": b"PK"}))


class TestSigningOnlyWhatWasReviewed(unittest.TestCase):
    """scripts/sign_release.py signs packages only when they hold the commit its maker reviewed. GitHub, git, the pinned
    downloads and the disk image are stood in for: nothing is fetched, opened or sent."""
    COMMIT = "a1" * 20
    CODE = {"VERSION": b"0.1.4\n", "jcc/app.py": b"one\ntwo\n", "jcc/run.sh": b"echo\n", "installer/windows/install.ps1": b"in\n",
            "installer/windows/uninstall.ps1": b"out\n", "installer/unpack.py": b"unpack\n", "installer/hologram.png": b"\x89PNG hologram",
            "installer/mac/build_helper.sh": b'cat > "$app" <<PLIST\n<plist>${version}</plist>\nPLIST\nmore\n', "installer/mac/Read me first.txt": b"note\n",
            **{"installer/mac/" + name: name.encode() + b"\n" for name in ("install.sh", "uninstall.sh", "sound_level.swift", "menu_bar.swift", "marks.swift", "launcher.swift")}}
    APP = ("VERSION", "jcc/app.py", "jcc/run.sh")

    def setUp(self):
        self.tool = TestSigningARelease.tool(self)
        self.tmp = Path(tempfile.mkdtemp(prefix="jcc-sign-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.sent, self.packages, self.tagged = [], {}, self.COMMIT
        self.patch(updates, "PUBLIC_KEY", TEST_KEY)
        self.patch(self.tool, "call", self.github)
        for patch in (mock.patch.dict("os.environ", {"JCC_UPDATE_SIGNING_KEY": SEED.hex(), "GITHUB_TOKEN": "made-up"}), mock.patch("builtins.print")):
            patch.start()
            self.addCleanup(patch.stop)

    def patch(self, where, name, value):
        patch = mock.patch.object(where, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def github(self, method, url, data=None, kind="", auth=""):
        if method != "GET":
            self.sent.append((method, url, data))
            return 201, b"{}"
        if "/releases/tags/" in url:
            assets = [{"name": name, "id": 1, "size": len(body), "browser_download_url": "get:" + name} for name, body in self.packages.items()]
            return 200, json.dumps({"assets": assets, "upload_url": "https://uploads.example/assets{?name}"}).encode()
        if "/git/ref/tags/" in url:
            return 200, json.dumps({"object": {"type": "tag", "sha": "7a"}}).encode()
        if url.endswith("/git/tags/7a"):
            return 200, json.dumps({"object": {"type": "commit", "sha": self.tagged}}).encode()
        return 200, self.packages[url[4:]]

    # ---- the maker's computer, and packages built as installer/ builds them
    def git(self, *args):
        if "archive" in args:
            windows = "core.autocrlf=true" in args
            return self.tar({name: data.replace(b"\n", b"\r\n") if windows and not name.endswith((".sh", ".png")) else data for name, data in self.CODE.items()})
        return {"rev-parse": self.head, "status": self.changes, "for-each-ref": self.local_tag}[args[0]].encode()

    @staticmethod
    def tar(files, mode="w"):
        import tarfile
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode=mode) as tar:
            for name, data in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(data)
                tar.addfile(member, io.BytesIO(data))
        return out.getvalue()

    @staticmethod
    def zip(files):
        import zipfile
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in files.items():
                z.writestr(name, data)
        return out.getvalue()

    @staticmethod
    def program(which):
        """What the window program is made of, in small."""
        if which == "windows":
            return [("JARVIS.exe", b"MZ window", 0o644, ""), ("resources/app/main.js", b"stub", 0o644, "")]
        return [("JARVIS.app/Contents/MacOS/JARVIS", which.encode(), 0o755, ""), ("JARVIS.app/Contents/Now", b"", 0o755, "MacOS"),
                ("JARVIS.app/Contents/Resources/AppIcon.icns", b"icns", 0o644, "")]

    def pack(self, files):
        import lzma
        whole = b"".join(data for _, data, _, _ in files)
        pieces = [whole[:5], whole[5:]]
        packed = [lzma.compress(piece) for piece in pieces]
        listed = {"files": [(name, len(data), mode, link) for name, data, mode, link in files], "pieces": [(len(p), len(w)) for p, w in zip(packed, pieces)]}
        return b"JARVIS-PACK 1\n" + json.dumps(listed).encode() + b"\n" + b"".join(packed)

    def maker(self):
        """A clean copy at the reviewed commit, and the four packages as the release workflow makes them from it."""
        import zipfile
        self.head, self.changes, self.local_tag = self.COMMIT, "", self.COMMIT
        windows, mac = self.tool.builders()
        self.patch(self.tool, "builders", lambda: (windows, mac))
        self.patch(self.tool, "git", self.git)
        self.patch(windows, "app_files", lambda repo: list(self.APP))
        self.patch(windows.desktop_runtime, "files", lambda which: iter(self.program(which)))
        self.patch(windows.desktop_runtime, "_dress_windows", lambda exe, version: None)

        def fetch(which):
            path = self.tmp / (which + ".tar.gz")
            if not path.exists():
                path.write_bytes(self.tar({"python/python.exe": which.encode()}, "w:gz"))
            return path
        self.patch(windows.runtime, "fetch", fetch)
        icon = mock.patch("jcc.tray.icon_bytes", lambda size: b"icon")
        icon.start()
        self.addCleanup(icon.stop)
        crlf = lambda name: self.CODE[name].replace(b"\n", b"\r\n")  # noqa: E731
        marks = {"runtime/VERSION": f"{windows.runtime.VERSION}+{windows.runtime.RELEASE}\n".encode(), "runtime/DESKTOP": windows.desktop_runtime.marker().encode() + b"\n"}
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as z:
            windows.runtime.add_to_zip(z, fetch("windows"), "")
        self.win = {"VERSION": crlf("VERSION"), "jcc/app.py": crlf("jcc/app.py"), "jcc/run.sh": self.CODE["jcc/run.sh"],
                    "install.ps1": crlf("installer/windows/install.ps1"), "uninstall.ps1": crlf("installer/windows/uninstall.ps1"),
                    "runtime/python.zip": inner.getvalue(), "runtime/desktop.pack": self.pack(self.program("windows")),
                    "runtime/unpack.py": crlf("installer/unpack.py"), "runtime/jarvis.ico": b"icon", **marks}
        inside = {**{name: self.CODE[name] for name in self.APP}, **{name: self.CODE["installer/mac/" + name] for name in mac.INSTALLER_FILES},
                  **{placed: placed.encode() for _, placed in mac.HELPERS}, "runtime/unpack.py": self.CODE["installer/unpack.py"], **marks}
        for chip in ("arm64", "x86_64"):
            inside[f"runtime/python-{chip}.tar.gz"] = fetch("mac-" + chip).read_bytes()
            inside[f"runtime/desktop-{chip}.pack"] = self.pack(self.program("mac-" + chip))
        self.inside = "Install JARVIS.app/Contents/Resources/jarvis-app/"
        self.app = {**{self.inside + name: data for name, data in inside.items()}, "Install JARVIS.app/Contents/Info.plist": b"<plist>0.1.4</plist>\n",
                    "Install JARVIS.app/Contents/MacOS/Install JARVIS": b"window", "Install JARVIS.app/Contents/Resources/hologram.png": self.CODE["installer/hologram.png"],
                    "Install JARVIS.app/Contents/Resources/AppIcon.icns": b"icns", "Install JARVIS.app/Contents/_CodeSignature/CodeResources": b"seal"}
        self.note = {"Read me first.txt": b"note\n"}
        self.image = {".background/window.tiff": b"tiff"}
        self.notes = {".DS_Store": b"\0\0\0\1Bud1 places", ".fseventsd/fseventsd-uuid": b"0F1E2D3C-4B5A-6978-8796-A5B4C3D2E1F0",
                      ".fseventsd/00000000001a2b3c": b"\x1f\x8b\x08 log"}                    # (macOS's own)
        self.build()

    def build(self, win=None, mac=None, dmg=None, setup=None):
        """The packages, with these files changed (None as its content: left out)."""
        kept = lambda files, change: {name: data for name, data in {**files, **(change or {})}.items() if data is not None}  # noqa: E731
        self.packages = {"JARVIS-windows.zip": self.zip(kept(self.win, win)), "JARVIS.dmg": b"a disk image",
                         "JARVIS-mac.zip": self.zip({"JARVIS Installer/" + name: data for name, data in kept({**self.app, **self.note}, mac).items()})}
        self.packages["JARVIS-Setup.exe"] = b"MZ" + (setup or self.packages["JARVIS-windows.zip"]) + b"code" + self.CODE["installer/hologram.png"] + b"end"
        volume = kept({**self.app, **self.image, **self.notes}, dmg)
        self.patch(self.tool, "dmg_files", lambda data: {name: (body, 0o100644) for name, body in volume.items()})

    def vouched(self):
        """The fingerprints of everything only the maker can vouch for."""
        built = [self.app[self.inside + name] for name in ("bin/jarvis-sound-level", "bin/jarvis-menu", "bin/jarvis-marks", "bin/jarvis-launcher")]
        built += [b"window", b"icns", b"seal", *self.image.values(), self.packages["JARVIS-Setup.exe"]]
        return [hashlib.sha256(data).hexdigest() for data in built]

    def refused(self, accepted=None, commit=COMMIT):
        with self.assertRaises(SystemExit) as stopped:
            self.tool.sign_release("v0.1.4", REPO, commit, self.vouched() if accepted is None else accepted)
        self.assertEqual(self.sent, [], "nothing was signed or sent")
        return str(stopped.exception)

    # ---- the tests
    def test_nothing_is_signed_without_the_reviewed_commit(self):
        self.packages = {name: b"served by GitHub" for name in self.tool.PACKAGES}
        with self.assertRaises(SystemExit):
            self.tool.sign_release("v0.1.4", REPO)
        self.assertEqual(self.sent, [])

    def test_packages_that_hold_the_commit_are_signed_once_the_rest_is_confirmed(self):
        self.maker()
        said = self.refused(accepted=[])
        for sha in self.vouched():
            self.assertIn(sha, said, "each part that cannot be compared is listed with its fingerprint")
        self.assertNotIn("jcc/app.py", said)
        self.assertNotIn("desktop", said, "what is pinned in the commit needs no confirmation")
        self.assertIn(self.vouched()[0], self.refused(accepted=self.vouched()[1:]), "each one is confirmed by itself")
        self.tool.sign_release("v0.1.4", REPO, self.COMMIT, self.vouched())
        self.assertEqual([url.split("name=")[1] for _, url, _ in self.sent], [updates.MANIFEST, updates.SIGNATURE])
        listed = updates.verified_manifest(self.sent[0][2], self.sent[1][2], "0.1.4")["files"]
        self.assertEqual({name: entry["sha256"] for name, entry in listed.items()}, {name: hashlib.sha256(data).hexdigest() for name, data in self.packages.items()})

    def test_a_file_of_the_project_that_differs_is_refused_in_every_kind_of_package(self):
        self.maker()
        other = b"one\ntwO\n"                                                # (as long as the real one, and its fingerprint is confirmed)
        for change in ({"win": {"jcc/app.py": other}}, {"win": {"install.ps1": b"IN\r\n"}}, {"mac": {self.inside + "jcc/app.py": other}},
                       {"mac": {self.inside + "jcc/app.py": b"one\r\ntwo\r\n"}}, {"mac": {"Install JARVIS.app/Contents/Info.plist": b"<plist>other</plist>\n"}},
                       {"dmg": {self.inside + "jcc/app.py": other}}, {"dmg": {self.inside + "install.sh": b"other\n"}},
                       {"setup": self.zip({**self.win, "jcc/app.py": other})}):
            with self.subTest(change=str(change)[:80]):
                self.build(**change)
                changed = [data for files in change.values() if isinstance(files, dict) for data in files.values()]
                said = self.refused(self.vouched() + [hashlib.sha256(data).hexdigest() for data in changed])
                self.assertIn({"win": "JARVIS-windows.zip", "mac": "JARVIS-mac.zip", "dmg": "JARVIS.dmg", "setup": "JARVIS-Setup.exe"}[next(iter(change))], said)

    def test_a_file_too_many_or_too_few_is_refused(self):
        self.maker()
        for change in ({"win": {"jcc/more.py": b"more"}}, {"win": {"jcc/app.py": None}}, {"mac": {self.inside + "jcc/more.py": b"more"}},
                       {"dmg": {"Another.app/Contents/MacOS/Another": b"more"}}, {"dmg": {self.inside + "VERSION": None}}):
            with self.subTest(change=str(change)):
                self.build(**change)
                self.assertIn(next(iter(next(iter(change.values())))), self.refused(self.vouched() + [hashlib.sha256(b"more").hexdigest()]))

    def test_the_python_and_the_window_program_must_be_the_pinned_ones(self):
        self.maker()
        files = self.program("mac-arm64")
        for change in ({"win": {"runtime/python.zip": self.zip({"python.exe": b"another"})}}, {"win": {"runtime/VERSION": b"another\n"}},
                       {"win": {"runtime/desktop.pack": self.pack([self.program("windows")[0], ("resources/app/main.js", b"evil", 0o644, "")])}},
                       {"mac": {self.inside + "runtime/python-arm64.tar.gz": self.tar({"python/python.exe": b"another"}, "w:gz")}},
                       {"mac": {self.inside + "runtime/desktop-arm64.pack": self.pack([("JARVIS.app/Contents/MacOS/JARVIS", b"another", 0o755, ""), *files[1:]])}},
                       {"dmg": {self.inside + "runtime/desktop-arm64.pack": self.pack(files[:1])}}):
            with self.subTest(change=list(change.values())[0].keys()):
                self.build(**change)
                self.assertIn(next(iter(next(iter(change.values())))), self.refused())

    def test_a_window_program_made_elsewhere_is_confirmed_by_its_fingerprint(self):
        self.maker()
        self.build(win={"runtime/desktop.pack": self.pack([("JARVIS.exe", b"MZ dressed", 0o644, ""), self.program("windows")[1]])})
        sha = hashlib.sha256(b"MZ dressed").hexdigest()
        self.assertIn(sha, self.refused())
        self.tool.sign_release("v0.1.4", REPO, self.COMMIT, [*self.vouched(), sha])
        self.assertEqual(len(self.sent), 2)

    def test_the_commit_the_tag_and_the_copy_have_to_agree(self):
        self.maker()
        self.assertIn("40", self.refused(commit=self.COMMIT[:12]))
        for name, value in (("head", "b2" * 20), ("changes", " M jcc/app.py\n"), ("local_tag", "b2" * 20), ("tagged", "b2" * 20)):
            with self.subTest(name), mock.patch.object(self, name, value):
                self.refused()
        with mock.patch.dict(self.CODE, {"VERSION": b"0.1.3\n"}):
            self.assertIn("0.1.3", self.refused())

    def test_the_reviewed_files_are_read_from_a_real_commit(self):
        import subprocess
        repo = self.tmp / "repo"
        (repo / "jcc").mkdir(parents=True)
        files = {"VERSION": b"0.1.4\n", ".gitattributes": b"*.sh text eol=lf\n", "jcc/a.py": b"one\ntwo\n", "jcc/b.sh": b"echo\n", "jcc/d.png": b"\0\n\0\n"}
        for name, data in files.items():
            (repo / name).write_bytes(data)

        def git(*args):
            return subprocess.run(["git", "-C", str(repo), "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false",
                                   "-c", "tag.gpgsign=false", *args], check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        git("config", "core.autocrlf", "false")
        git("add", "-A")
        git("commit", "-q", "-m", "reviewed")
        git("tag", "-a", "v0.1.4", "-m", "the release")
        commit = git("rev-parse", "HEAD")
        self.patch(self.tool, "ROOT", repo)
        plain, windows = self.tool.reviewed(commit, "v0.1.4", "0.1.4")
        self.assertEqual(plain, files)
        self.assertEqual(windows["jcc/a.py"], b"one\r\ntwo\r\n")
        for same in ("jcc/b.sh", "jcc/d.png"):
            self.assertEqual(windows[same], files[same])
        (repo / "jcc" / "more.py").write_bytes(b"more")
        with self.assertRaisesRegex(SystemExit, "changes that are not in the commit"):
            self.tool.reviewed(commit, "v0.1.4", "0.1.4")
        git("add", "-A")
        git("commit", "-q", "-m", "later")
        with self.assertRaisesRegex(SystemExit, "not at that commit"):
            self.tool.reviewed(commit, "v0.1.4", "0.1.4")
        with self.assertRaisesRegex(SystemExit, "does not point to that commit"):
            self.tool.reviewed(git("rev-parse", "HEAD"), "v0.1.4", "0.1.4")

    def test_a_zip_that_programs_could_read_differently_is_not_opened(self):
        import warnings
        import zipfile
        (self.tmp / "é.txt").write_bytes(b"cccc")
        with zipfile.ZipFile(self.tmp / "made.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.write(self.tmp / "é.txt", "é.txt")
            z.writestr("runtime/python.zip", b"PK", compress_type=zipfile.ZIP_STORED)
        self.assertEqual(sorted(self.tool.unzip((self.tmp / "made.zip").read_bytes())), ["runtime/python.zip", "é.txt"], "as the builds write it")
        whole = self.zip({"a.txt": b"aaaa", "b.txt": b"bbbb"})
        self.assertEqual(sorted(self.tool.unzip(whole)), ["a.txt", "b.txt"])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            twice = io.BytesIO()
            with zipfile.ZipFile(twice, "w") as z:
                z.writestr("a.txt", b"one")
                z.writestr("a.txt", b"two")
        for odd in (b"before" + whole, whole + b"after", whole.replace(b"a.txt", b"c.txt", 1), twice.getvalue()):
            with self.assertRaises(Exception):
                self.tool.unzip(odd)

    def test_a_disk_image_is_opened_on_a_mac_only_and_confirmed_as_a_whole_elsewhere(self):
        real = self.tool.dmg_files
        self.maker()
        self.patch(self.tool, "dmg_files", real)
        sha = hashlib.sha256(self.packages["JARVIS.dmg"]).hexdigest()
        with mock.patch.object(self.tool.sys, "platform", "win32"):
            said = self.refused()
            self.assertIn(f"{sha}  JARVIS.dmg: not opened", said)
            self.assertNotIn("do not match", said)
            self.tool.sign_release("v0.1.4", REPO, self.COMMIT, [*self.vouched(), sha])
        self.assertEqual(len(self.sent), 2)
        printed = " ".join(str(call.args[0]) for call in print.call_args_list)
        self.assertIn("JARVIS.dmg was not opened", printed, "it is said when it was confirmed too")

    def test_a_disk_image_that_does_not_open_on_a_mac_is_refused(self):
        real = self.tool.dmg_files
        self.maker()
        self.patch(self.tool, "dmg_files", real)
        sha = hashlib.sha256(self.packages["JARVIS.dmg"]).hexdigest()
        with mock.patch.object(self.tool.sys, "platform", "darwin"), \
                mock.patch.object(self.tool.subprocess, "run", return_value=mock.Mock(returncode=1, stdout=b"")):
            self.assertIn("JARVIS.dmg could not be checked", self.refused([*self.vouched(), sha]))

    def test_what_macos_writes_into_a_disk_image_is_not_listed_but_anything_else_there_is(self):
        self.maker()
        said = self.refused(accepted=[])
        for name in self.notes:
            self.assertNotIn(name, said)
        script, program = b"#!/bin/sh\necho\n", b"\xcf\xfa\xed\xfe program"
        for name, data, mode in ((".DS_Store", script, 0o644), (".DS_Store", self.notes[".DS_Store"], 0o755), (".fseventsd/fseventsd-uuid", script, 0o644),
                                 (".fseventsd/00000000001a2b3c", program, 0o644), (".fseventsd/run.sh", script, 0o644),
                                 (".fseventsd/run.command", self.notes[".fseventsd/00000000001a2b3c"], 0o644),
                                 (".fseventsd/Tool.app/Contents/MacOS/Tool", program, 0o755)):
            with self.subTest(name=name, mode=oct(mode), data=data):
                volume = {one: (body, 0o100644) for one, body in {**self.app, **self.image, **self.notes}.items()}
                volume[name] = data, 0o100000 | mode
                self.patch(self.tool, "dmg_files", lambda _, volume=volume: volume)
                self.assertIn(f"{hashlib.sha256(data).hexdigest()}  JARVIS.dmg: {name}", self.refused())

    def test_a_disk_image_with_one_volume_is_read_and_closed_again(self):
        import plistlib
        volume, asked = self.tmp / "volume", []
        (volume / "jcc").mkdir(parents=True)
        (volume / "jcc" / "app.py").write_bytes(b"app")
        for places in ([volume], [volume, self.tmp / "second"]):
            asked.clear()
            listed = plistlib.dumps({"system-entities": [{"dev-entry": "/dev/disk9"}, *({"mount-point": str(place)} for place in places)]})
            with mock.patch.object(self.tool.sys, "platform", "darwin"), \
                    mock.patch.object(self.tool.subprocess, "run", lambda argv, **kw: asked.append(argv) or mock.Mock(returncode=0, stdout=listed)):
                if len(places) == 1:
                    self.assertEqual({name: data for name, (data, _) in self.tool.dmg_files(b"image").items()}, {"jcc/app.py": b"app"})
                else:
                    with self.assertRaises(ValueError):
                        self.tool.dmg_files(b"image")
            self.assertEqual([argv[1] for argv in asked], ["attach", *["detach"] * len(places)])
            self.assertIn("-readonly", asked[0])
