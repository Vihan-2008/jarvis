"""Quit JARVIS from the tray ends all of this copy and nothing else (jcc/shutdown.py); starting at sign-in is off unless
turned on (jcc/autostart.py, installer/windows/install.ps1)."""
import os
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

    def test_the_question_only_when_jobs_run(self):
        self.assertEqual(tray._quit_question(0), "")
        self.assertIn("1 coding job is still running", tray._quit_question(1))
        self.assertIn("3 coding jobs are still running", tray._quit_question(3))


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
