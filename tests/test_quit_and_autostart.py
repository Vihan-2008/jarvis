"""Quit JARVIS from the tray ends all of this copy and nothing else (jcc/shutdown.py); starting at sign-in is off unless
turned on (jcc/autostart.py, installer/windows/install.ps1)."""
import plistlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jcc import autostart, shutdown, system, tray
from jcc.config import ROOT

PY = r"C:\App\runtime\python\pythonw.exe"


def row(pid, ppid, name="pythonw.exe", exe=PY, cmd=""):
    return {"pid": pid, "ppid": ppid, "name": name, "exe": exe, "cmd": cmd}


class Targets(unittest.TestCase):
    def setUp(self):
        self.state = Path(r"C:\Data\JarvisCommand")
        self.rows = [
            row(1, 0, "explorer.exe", r"C:\Windows\explorer.exe"),
            row(10, 1, cmd=PY + " -m jcc gui --no-browser"),                    # the service
            row(11, 10, "node.exe", r"C:\node.exe", "claude ..."),              # a job it started
            row(12, 11, "cmd.exe", r"C:\cmd.exe", "cmd /c build"),             # and what that started
            row(20, 10, cmd=PY + " -m jcc.tray"),                               # the tray, started again by the service
            row(21, 20, "powershell.exe", r"C:\ps.exe", "Get-CimInstance"),     # the tray's own look-up
            row(30, 1, cmd=PY + " -m jcc.local_history"),
            row(31, 1, cmd=PY + " -m jcc.maintenance"),
            row(40, 1, "msedge.exe", r"C:\Edge\msedge.exe", r'msedge --app=http://127.0.0.1:8765/ --user-data-dir="C:\Data\JarvisCommand\window-profile"'),
            row(41, 40, "msedge.exe", r"C:\Edge\msedge.exe", r'msedge --type=renderer --user-data-dir="C:\Data\JarvisCommand\window-profile"'),
            row(50, 1, "msedge.exe", r"C:\Edge\msedge.exe", "msedge https://example.com"),          # the owner's own browsing
            row(60, 1, "python.exe", r"C:\Python312\python.exe", r"python -m jcc gui --port 8790"),   # another copy of JARVIS
        ]

    def test_ends_this_copy_service_first_and_never_itself_or_others(self):
        ended = shutdown.targets(self.rows, [PY], self.state, service=10, me=20)
        self.assertEqual(ended[0], 10, "the service first, so nothing starts the helpers again")
        self.assertEqual(set(ended), {10, 11, 12, 30, 31, 40, 41}, "jobs, helpers and JARVIS's own windows")
        self.assertNotIn(20, ended, "not the tray that is quitting (it ends itself)")
        self.assertNotIn(21, ended, "nor what it started")
        self.assertNotIn(50, ended, "not the owner's own browser")
        self.assertNotIn(60, ended, "not another JARVIS run by another Python")

    def test_quit_all_ends_each_one_by_itself(self):
        calls = []
        with mock.patch.object(system, "PLATFORM", "win32"), mock.patch.object(system, "background_python", return_value=PY):
            cfg = mock.Mock(state_dir=self.state)
            ended = shutdown.quit_all(cfg, me=20, run=lambda argv, **k: calls.append(argv), listing=lambda run: self.rows,
                                      owner=lambda port, run: 10)
        self.assertEqual([c[2] for c in calls], [str(p) for p in ended])
        self.assertTrue(all(c[:2] == ["taskkill", "/PID"] and "/T" not in c for c in calls), "never a whole tree: the tray is in it")

    def test_quit_does_not_need_powershell_to_find_jarvis(self):
        for told in ('[{"ProcessId":10,"CommandLine":"a "quoted" word"}]', "", "not a list"):
            with mock.patch.object(system, "PLATFORM", "win32"), mock.patch.object(shutdown, "_asked_of_windows", return_value=self.rows) as asked:
                self.assertEqual(shutdown.processes(lambda *a, **k: mock.Mock(stdout=told)), self.rows, told)
                asked.assert_called_once()

    @unittest.skipUnless(system.kind() == "windows", "Windows")
    def test_both_ways_know_the_same_programs_whatever_their_command_lines_hold(self):
        import os
        import subprocess
        import sys
        other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "she said \u201cafter\u201d and left"])
        try:
            told, asked = ({r["pid"]: r for r in rows} for rows in (shutdown.processes(), shutdown._asked_of_windows()))
            self.assertIn("\u201cafter\u201d", told[other.pid]["cmd"])
            self.assertEqual((asked[other.pid]["ppid"], asked[other.pid]["name"]), (os.getpid(), told[other.pid]["name"]))
            self.assertTrue(shutdown.still_there([other.pid], owner=lambda port, run: 0))
        finally:
            other.kill()
            other.wait()

    def test_it_looks_whether_jarvis_is_gone_and_tries_once_more(self):
        for stays, gone, turns in ((0, True, 1), (12, True, 2), (99, False, 2)):
            quits, looks = [], iter([True] * stays + [False] * 40)
            self.assertIs(shutdown.quit_for_sure(None, quit=lambda cfg: quits.append(1) or [1], there=lambda ended: next(looks), pause=lambda s: None), gone)
            self.assertEqual(len(quits), turns)

    def test_the_question_only_when_jobs_run(self):
        self.assertEqual(tray._quit_question(0), "")
        self.assertIn("1 coding job is still running", tray._quit_question(1))
        self.assertIn("3 coding jobs are still running", tray._quit_question(3))


class OnAMac(unittest.TestCase):
    PYTHON = "/Users/a/Applications/JARVIS/runtime/python/bin/python3"
    APP = "/Applications/JARVIS.app/Contents/MacOS/JARVIS"

    def rows(self, state):
        return [
            row(10, 1, "python3", self.PYTHON, self.PYTHON + " -m jcc gui --no-browser"),
            row(11, 10, "node", "/opt/node", "claude"),
            {**row(12, 1, "Python", "/Library/Frameworks/Python", "/Library/Frameworks/Python -m jcc.maintenance"), "ours": True},     # (its path changed; its folder says whose)
            row(20, 10, "python3", self.PYTHON, self.PYTHON + " -m jcc.tray"),
            row(21, 20, "jarvis-menu", "/x/bin/jarvis-menu", "/x/bin/jarvis-menu"),
            row(30, 1, "JARVIS", self.APP, self.APP + " --background"),
            row(31, 1, "JARVIS Helper", "", "/Applications/JARVIS.app/Contents/Frameworks/JARVIS Helper.app/Contents/MacOS/JARVIS Helper --type=gpu"),
            row(40, 1, "Google Chrome", "", f"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome --headless=new --user-data-dir={state}/web-profile"),
            row(41, 1, "Google Chrome", "", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            row(50, 1, "Python", "/other/python3", "/other/python3 -m jcc gui"),
        ]

    def test_ends_this_copy_and_nothing_else(self):
        state = Path("/data/JarvisCommand")
        ended = shutdown.targets(self.rows(state), [self.PYTHON], state, service=10, me=20, window=self.APP)
        self.assertEqual((ended[0], set(ended)), (10, {10, 11, 12, 30, 31, 40}))

    def test_the_list_of_processes_and_the_ports_owner_are_read_from_the_mac(self):
        def run(argv, **k):
            if argv[0] == "ps":
                return mock.Mock(stdout="   10     1 /a b/python3\n   11    10 zsh\n" if "comm=" in argv[-1] else
                                 "   10     1 /a b/python3 -m jcc gui\n   11    10 -zsh\n")
            return mock.Mock(stdout=f"p10\nfcwd\nn{ROOT}\n" if "cwd" in argv else "10\n")
        with mock.patch.object(system, "PLATFORM", "darwin"), mock.patch("os.path.isdir", return_value=False):    # (a Mac has no /proc; Linux has, and a process 10 in it)
            rows = shutdown.processes(run)
            self.assertEqual([(r["pid"], r["ppid"], r["exe"], r["ours"]) for r in rows], [(10, 1, "/a b/python3", True), (11, 10, "zsh", False)])
            self.assertEqual(shutdown.port_owner(8765, run), 10)

    def test_each_is_asked_to_stop_and_ended_when_it_does_not(self):
        left, sent = {1, 2}, []

        def kill(pid, sign):
            if pid not in left:
                raise ProcessLookupError
            sent.append((pid, sign))
            if pid == 1 and sign:
                left.discard(1)                        # (this one listens; the other has to be ended)
        shutdown._end([1, 2, 3], seconds=0.4, kill=kill, pause=lambda s: None)
        self.assertEqual([p for p, sign in sent if sign], [1, 2, 2])

    def test_starting_at_login_is_one_file_that_opens_the_app(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(system, "PLATFORM", "darwin"):
            folder, root = Path(tmp) / "LaunchAgents", Path(tmp) / "app"
            root.mkdir()
            (root / ".app-bundle").write_text("/Applications/JARVIS.app\n", "utf-8")
            self.assertFalse(autostart.enabled(folder), "off unless turned on")
            self.assertTrue(autostart.set_enabled(True, folder, root))
            path = folder / "local.jarvis.background.plist"
            made = plistlib.loads(path.read_bytes())
            self.assertEqual(made["ProgramArguments"], ["/usr/bin/open", "-g", "-j", "-a", "/Applications/JARVIS.app", "--args", "--background"])
            self.assertIs(made["RunAtLoad"], True)
            self.assertEqual((root / ".login-agent").read_text("utf-8").strip(), str(path), "the uninstaller finds it here")
            self.assertFalse(autostart.set_enabled(False, folder, root))
            self.assertFalse(path.exists() or (root / ".login-agent").exists())

    def test_what_finished_is_shown_by_the_app_or_as_a_plain_notification(self):
        from jcc import notices
        with tempfile.TemporaryDirectory() as tmp:
            cfg, asked, said = mock.Mock(state_dir=Path(tmp)), [], []
            shown = {"shown": True}
            with mock.patch.object(notices, "take", lambda cfg: [{"status": "done", "chat": "c1"}]), mock.patch.object(tray, "_say_so", said.append), \
                    mock.patch.object(notices, "words", lambda cfg, waiting: ("JARVIS finished", "JARVIS finished a task.", "c1")), \
                    mock.patch("jcc.learning.settings", lambda cfg: {}), \
                    mock.patch.object(tray, "ask_service", lambda cfg, action, text="", **more: asked.append((action, more)) or (shown if action == "notify" else {"app": True})):
                tray.deliver_on_mac(cfg)
                self.assertEqual((asked[-1], said), (("notify", {"title": "JARVIS finished", "chat": "c1", "quiet": True}), []))
                shown["shown"] = False
                tray.deliver_on_mac(cfg)
                self.assertEqual(said, ["JARVIS finished a task."])
            self.assertTrue((Path(tmp) / "tray-alive").exists())


class StartAtSignIn(unittest.TestCase):
    def test_on_makes_the_shortcut_and_lists_it_off_removes_both(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(system, "PLATFORM", "win32"):
            folder, root = Path(tmp) / "Startup", Path(tmp) / "app"
            root.mkdir()
            (root / ".shortcuts").write_text(r"C:\Desktop\JARVIS.lnk" + "\n", "utf-8")
            self.assertFalse(autostart.enabled(folder), "off unless turned on")

            def make(argv, env=None, **k):
                Path(env["JCC_LINK"]).write_text("link", "utf-8")
                self.assertEqual(env["JCC_ROOT"], str(root))
            self.assertTrue(autostart.set_enabled(True, folder, root, run=make))
            self.assertTrue(autostart.enabled(folder))
            self.assertIn(str(autostart.link(folder)), (root / ".shortcuts").read_text("utf-8"), "the uninstaller removes it too")
            self.assertFalse(autostart.set_enabled(False, folder, root))
            self.assertFalse(autostart.link(folder).exists())
            self.assertEqual((root / ".shortcuts").read_text("utf-8").split(), [r"C:\Desktop\JARVIS.lnk"])


class Installer(unittest.TestCase):
    def test_a_first_install_does_not_start_at_sign_in(self):
        text = (ROOT / "installer" / "windows" / "install.ps1").read_text("utf-8")
        self.assertIn("$Autostart = $isUpdate -and (Test-Path", text)
        self.assertNotIn("(-not $isUpdate) -or", text)


if __name__ == "__main__":
    unittest.main()
