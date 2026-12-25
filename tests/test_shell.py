"""JARVIS's own app window program, seen from the service (jcc/shell.py): its orders, what it says, and who may ask."""
import hashlib
import hmac
import http.client
import json
import os
import re
import subprocess
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from jcc import config, desktop, shell, shutdown, system
from tests.helpers import EngineTestCase
from tests.test_gui import GuiTestCase


def run_of(cfg, clock=time.time, start=None):
    starts = []
    return shell.Shell(cfg, 8799, start=start or (lambda: starts.append(1) or True), clock=clock), starts


class ShellCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)


class TestOrders(ShellCase):
    def test_an_order_is_handed_over_once_and_in_turn(self):
        line, starts = run_of(self.cfg)
        line.ask({"state": {"main": {"open": True}}})
        self.assertTrue(line.tell("main", listen=True))
        self.assertTrue(line.tell("full", on=True))
        orders = line.ask({"after": 0, "wait": 0})["commands"]
        self.assertEqual([(o["n"], o["do"]) for o in orders], [(1, "main"), (2, "full")])
        self.assertEqual(line.ask({"after": 2, "wait": 0})["commands"], [])
        self.assertEqual(starts, [], "it runs: it is not started again")

    def test_a_waiting_request_is_answered_the_moment_there_is_an_order(self):
        line, _ = run_of(self.cfg)
        line.ask({"state": {"main": {"open": False}}})
        got = []
        waiting = threading.Thread(target=lambda: got.append((line.ask({"after": 0, "wait": 5}), time.monotonic())))
        began = time.monotonic()
        waiting.start()
        time.sleep(0.1)
        line.tell("main")
        waiting.join(5)
        self.assertEqual(got[0][0]["commands"][0]["do"], "main")
        self.assertLess(got[0][1] - began, 2)

    def test_when_it_does_not_run_it_is_started_once_and_finds_the_order(self):
        line, starts = run_of(self.cfg)
        self.assertTrue(line.tell("show", kind="bar"))
        self.assertTrue(line.tell("show", kind="bar"))
        self.assertEqual(len(starts), 1)
        self.assertEqual(len(line.ask({"after": 0, "wait": 0})["commands"]), 2)
        self.assertFalse(run_of(self.cfg)[0].tell("full", wake=False, on=True), "leaving full screen starts nothing")
        self.assertFalse(run_of(self.cfg, start=lambda: None)[0].tell("main"), "a copy without the program says so")

    def test_an_old_order_is_forgotten(self):
        now = [1000.0]
        line, _ = run_of(self.cfg, clock=lambda: now[0])
        line.tell("main")
        now[0] += shell.FRESH + 1
        self.assertEqual(line.ask({"after": 0, "wait": 0})["commands"], [])

    def test_one_that_is_gone_no_longer_counts_as_open(self):
        now = [1000.0]
        line, _ = run_of(self.cfg, clock=lambda: now[0])
        line.ask({"state": {"main": {"open": True, "focused": True}}})
        self.assertTrue(line.alive() and line.main_open() and line.main_focused())
        now[0] += shell.QUIET + 1
        self.assertFalse(line.alive() or line.main_open() or line.main_focused())

    def test_where_the_window_is_is_kept_for_the_next_start(self):
        line, _ = run_of(self.cfg)
        line.ask({"state": {"main": {"open": True, "box": {"x": 30, "y": 40, "width": 1100, "height": 700, "max": False}}}})
        saved = json.loads((self.cfg.state_dir / "window.json").read_text("utf-8"))
        self.assertEqual([saved[k] for k in ("x", "y", "width", "height")], [30, 40, 1100, 700])
        line.ask({"state": {"main": {"open": True, "box": {"x": "no"}}}})           # (nonsense is not kept, and breaks nothing)
        self.assertEqual(json.loads((self.cfg.state_dir / "window.json").read_text("utf-8"))["x"], 30)

    def test_bad_requests(self):
        line, _ = run_of(self.cfg)
        with self.assertRaises(ValueError):
            line.ask([])
        self.assertEqual(line.ask({"after": True}), {"ok": True})

    # ---- the small windows
    def test_the_listening_window_is_asked_for_once_while_it_comes_up(self):
        now = [1000.0]
        line, _ = run_of(self.cfg, clock=lambda: now[0])
        line.ask({"state": {"main": {"open": True}}})
        panel = shell.Panel(self.cfg, line)
        for _ in range(5):
            panel.show()
            now[0] += 0.4
        self.assertEqual([o["do"] for o in line.ask({"after": 0, "wait": 0})["commands"]], ["show"])
        line.ask({"state": {"mini": {"alive": True, "shown": True}}})
        now[0] += 5
        panel.show()
        panel.hide()
        self.assertEqual([o["do"] for o in line.ask({"after": 1, "wait": 0})["commands"]], ["hide"])

    def test_it_comes_back_where_it_was_put(self):
        line, _ = run_of(self.cfg)
        panel = shell.Panel(self.cfg, line)
        self.assertIsNone(panel.gap)
        line.ask({"state": {"gap": [40, 200]}})
        panel.placed()
        self.assertEqual(shell.Panel(self.cfg, line).gap, [40, 200])
        line.ask({"state": {"gap": ["x", 1]}})
        panel.placed()
        self.assertEqual(panel.gap, [40, 200])

    def test_the_chat_bar_comes_and_goes_with_its_shortcut(self):
        line, _ = run_of(self.cfg)
        bar = shell.Bar(self.cfg, line)
        self.assertTrue(bar.toggle())
        line.ask({"state": {"bar": {"alive": True, "shown": True, "focused": True}}})
        self.assertFalse(bar.toggle())
        line.ask({"state": {"bar": {"alive": True, "shown": True, "focused": False}}})
        self.assertTrue(bar.toggle(), "behind another window it comes to the front")
        bar.resize(9999)
        self.assertEqual(line.ask({"after": 0, "wait": 0})["commands"][-1]["high"], 460)


class TestTheWindowOf1_0(ShellCase):
    def rows(self):
        state = self.cfg.state_dir
        return [{"pid": 1, "ppid": 0, "name": "msedge.exe", "exe": "", "cmd": f'"msedge.exe" --app=http://127.0.0.1:8765 "--user-data-dir={state / 'window-profile'}" --no-first-run'},
                {"pid": 2, "ppid": 1, "name": "msedge.exe", "exe": "", "cmd": f'"msedge.exe" --type=gpu-process "--user-data-dir={state / 'window-profile'}"'},
                {"pid": 3, "ppid": 0, "name": "msedge.exe", "exe": "", "cmd": f"msedge --user-data-dir={state / 'window-profile-of-mine'}"},
                {"pid": 4, "ppid": 0, "name": "msedge.exe", "exe": "", "cmd": '"msedge.exe" --app=http://127.0.0.1:8765'},
                {"pid": 5, "ppid": 0, "name": "chrome", "exe": "", "cmd": f"chrome --user-data-dir={state / 'chat-bar-profile'}"}]

    def test_only_browsers_with_jarviss_own_profiles_are_closed(self):
        self.assertEqual(shutdown.left_over(self.rows(), self.cfg.state_dir), [1, 5])

    def test_nothing_is_looked_at_when_none_runs(self):
        self.assertEqual(shutdown.close_browser_windows(self.cfg, listing=lambda run: self.fail("not needed")), [])

    def test_they_are_asked_to_close_and_then_ended(self):
        (self.cfg.state_dir / "window-profile").mkdir()
        (self.cfg.state_dir / "window-profile" / "lockfile").write_text("")
        told, ended = [], []
        with mock.patch.object(system, "kind", lambda: "windows"), mock.patch.object(system, "no_window", lambda: 0):
            shutdown.close_browser_windows(self.cfg, lambda argv, **k: told.append(argv[2:]), lambda run: self.rows(), pause=lambda s: None)
        self.assertEqual(told, [["1", "/T"], ["5", "/T"], ["1", "/T", "/F"], ["5", "/T", "/F"]])
        with mock.patch.object(system, "kind", lambda: "mac"):
            shutdown.close_browser_windows(self.cfg, lambda *a, **k: None, lambda run: self.rows(), end=ended.extend)
        self.assertEqual(ended, [1, 5])

    def test_it_is_done_once_and_only_when_its_own_window_is_open(self):
        line, _ = run_of(self.cfg)
        with mock.patch.object(shutdown, "close_browser_windows") as close:
            line.ask({"state": {"main": {"open": False}}})
            time.sleep(0.05)
            self.assertEqual(close.call_count, 0)
            line.ask({"state": {"main": {"open": True}}})
            line.ask({"state": {"main": {"open": True}}})
            time.sleep(0.1)
            self.assertEqual(close.call_count, 1)


class TestStarting(ShellCase):
    def test_it_is_started_with_its_folder_and_port_and_a_clean_environment(self):
        got = {}
        with mock.patch.dict(os.environ, {"ELECTRON_RUN_AS_NODE": "1"}), mock.patch.object(system, "PLATFORM", "win32"), \
                mock.patch.object(subprocess, "Popen", lambda command, **kw: got.update(command=command, env=kw["env"])):
            shell.launch(self.cfg, 8765, "--listen", found=Path("C:/J/runtime/desktop/JARVIS.exe"))
        self.assertEqual(got["command"][1:], [f"--jarvis-state={self.cfg.state_dir}", "--jarvis-port=8765", "--listen"])
        self.assertNotIn("ELECTRON_RUN_AS_NODE", got["env"])

    def test_on_a_mac_macos_starts_it(self):
        with mock.patch.object(system, "PLATFORM", "darwin"):
            made = shell.command(Path("/Applications/JARVIS.app/Contents/MacOS/JARVIS"), self.cfg, 8765, "--background")
        self.assertEqual(made[:5], ["/usr/bin/open", "-g", "-j", "-a", str(Path("/Applications/JARVIS.app"))])

    def test_one_that_ends_with_an_error_leaves_the_window_to_the_browser(self):
        class Ended:
            def __init__(self, code): self.code = code
            def wait(self, timeout): return self.code

        class Running:
            def wait(self, timeout): raise subprocess.TimeoutExpired("JARVIS", timeout)
        self.assertTrue(desktop._held(Running()))
        self.assertTrue(desktop._held(Ended(0)))
        self.assertFalse(desktop._held(Ended(3221225781)))
        self.assertFalse(desktop._held(None))

    def test_quitting_ends_this_copys_program_and_no_other(self):
        rows = [{"pid": 5, "ppid": 1, "name": "JARVIS.exe", "exe": r"C:\J\runtime\desktop\JARVIS.exe", "cmd": "JARVIS.exe"},
                {"pid": 6, "ppid": 5, "name": "JARVIS.exe", "exe": r"C:\J\runtime\desktop\JARVIS.exe", "cmd": "JARVIS.exe --type=renderer"},
                {"pid": 7, "ppid": 1, "name": "JARVIS.exe", "exe": r"C:\Dev\runtime\desktop\JARVIS.exe", "cmd": "JARVIS.exe"}]
        self.assertEqual(sorted(shutdown.targets(rows, [], Path(r"C:\S"), 0, 99, r"C:\J\runtime\desktop\JARVIS.exe")), [5, 6])
        self.assertEqual(shutdown.targets(rows, [], Path(r"C:\S"), 0, 99, ""), [])


class TestMovingTheWindow(unittest.TestCase):
    """Its owner moves the window by the top of its page. (On GitHub's machines scripts/window_check.py does it with the mouse.)"""
    CSS = re.sub(r"/\*.*?\*/", "", (config.ROOT / "jcc" / "static" / "nova.css").read_text("utf-8"), flags=re.S)

    def rules(self, wanted):
        return [names for names, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self.CSS) if re.search(wanted, body)]

    def test_the_top_of_the_page_moves_it(self):
        self.assertTrue(any(".topbar" in names for names in self.rules(r"app-region:drag")))

    def test_nothing_that_lies_over_the_whole_page_stops_that(self):
        """An invisible layer counts too: in 1.1.0 two of them made the window impossible to move."""
        layers = {name for names in self.rules(r"position:fixed;inset:0[;}]?") for name in re.findall(r"[.#][\w-]+(?=\s*(?:,|$))", names.strip())}
        self.assertIn(".nv-side-shade", layers)
        held = " ".join(self.rules(r"app-region:no-drag"))
        self.assertEqual([name for name in sorted(layers) if re.search(re.escape(name) + r"(?![\w-])", held)], [])

    def test_the_chat_title_is_still_there_to_be_renamed(self):
        self.assertTrue(any("#chat-title" in names for names in self.rules(r"app-region:no-drag")))

    def test_on_the_start_page_the_unseen_title_does_not_hold_the_window(self):
        self.assertTrue(any("body.nv-home" in names and "#chat-title" in names and "#project-pill" in names for names in self.rules(r"app-region:drag")))


class TestProof(unittest.TestCase):
    def test_the_service_signs_the_programs_word(self):
        word = "ab" * 24
        self.assertEqual(shell.proof("key", word), hmac.new(b"key", b"jarvis-shell:" + word.encode(), hashlib.sha256).hexdigest())
        for bad in ("", "xyz", None, "AB" * 24, "a" * 1000):
            with self.assertRaises(ValueError):
                shell.proof("key", bad)


class TestOverHttp(GuiTestCase):
    def setUp(self):
        super().setUp()
        self.state.shell = shell.Shell(self.state.cfg, self.port, start=lambda: True)

    def post(self, route, body, key=None, **more):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        c.request("POST", route, body=json.dumps(body), headers={"Host": f"127.0.0.1:{self.port}", "Content-Type": "application/json",
                                                                 **({"X-JCC-Tray": key} if key else {}), **more})
        answer = c.getresponse()
        found = answer.status, json.loads(answer.read() or b"{}")
        c.close()
        return found

    def test_the_service_proves_itself_to_anyone_and_takes_only_the_program(self):
        word = "0f" * 24
        self.assertEqual(self.post("/api/shell/hello", {"word": word}), (200, {"proof": shell.proof(self.state.tray_key, word)}))
        self.assertEqual(self.post("/api/shell/hello", {"word": "?"})[0], 400)
        self.assertEqual(self.post("/api/shell", {"after": 0})[0], 403)
        self.assertEqual(self.post("/api/shell", {"after": 0}, self.state.token)[0], 403, "the page's own token is not enough")
        self.assertEqual(self.post("/api/shell", {"after": 0}, self.state.tray_key, Origin="http://evil.example")[0], 403)
        self.state.shell.tell("main")
        status, news = self.post("/api/shell", {"after": 0, "wait": 0, "state": {"main": {"open": True}}}, self.state.tray_key)
        self.assertEqual((status, news["commands"][0]["do"]), (200, "main"))
        self.assertTrue(self.state.shell.main_open())

    def test_a_clicked_notification_opens_its_chat(self):
        told = []
        self.state.assistant.emit = lambda kind, **more: told.append((kind, more))
        self.assertEqual(self.post("/api/shell", {"open": "20261223-abc"}, self.state.tray_key)[0], 200)
        self.post("/api/shell", {"open": "../x"}, self.state.tray_key)
        self.assertEqual(told, [("open_chat", {"chat": "20261223-abc"})])


if __name__ == "__main__":
    unittest.main()
