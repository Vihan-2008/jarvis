"""The install helper (jcc/update_helper.py), with the installer, JARVIS's processes and its answering stood in for:
an update that works, one whose new version does not start (the old one must come back), one whose installer fails,
a package that was changed after it was checked, and a package that tries to write outside its own folder."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from jcc import update_helper as helper


class HelperCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="jcc-update-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, ignore_errors=True))
        self.app, self.state = self.tmp / "app", self.tmp / "state"
        for folder in (self.app / "jcc", self.app / "config", self.state):
            folder.mkdir(parents=True)
        self.write(self.app, {"VERSION": "0.1.3\n", "jcc/__init__.py": "OLD = True\n", "jcc/gone.py": "x = 1\n",
                              "config/default.toml": "old = 1\n"})
        (self.app / ".jarvis-files").write_text("VERSION\njcc/__init__.py\njcc/gone.py\nconfig/default.toml\n", "utf-8")
        (self.app / "config" / "local.toml").write_text("[paths]\nvault = 'mine'\n", "utf-8")       # the owner's own
        (self.app / "my notes.txt").write_text("the owner's own file", "utf-8")
        (self.state / "update-status.json").write_text(json.dumps({"ready": {"version": "0.1.4"}, "available": True}), "utf-8")
        self.events, self.answers = [], []

    @staticmethod
    def write(root: Path, files: dict) -> None:
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, "utf-8")

    def package(self, version="0.1.4", extra=None, broken_paths=False) -> tuple[Path, str]:
        """A release package: the app's new files, and an installer beside them."""
        target = self.tmp / f"package-{version}.zip"
        top = "JARVIS Installer/.jarvis-app/" if os.name != "nt" else ""
        files = {"VERSION": version + "\n", "jcc/__init__.py": "NEW = True\n", "jcc/added.py": "y = 2\n", "config/default.toml": "new = 1\n",
                 "install.ps1" if os.name == "nt" else "install.sh": "# the installer\n", **(extra or {})}
        with zipfile.ZipFile(target, "w") as z:
            for name, text in files.items():
                z.writestr(top + name, text)
            if broken_paths:
                z.writestr("../outside.txt", "escaped")
        return target, hashlib.sha256(target.read_bytes()).hexdigest()

    def run_fake(self, installer_ok=True, installs_version=None):
        """Stands in for every program the helper runs: listing JARVIS's processes, stopping them, and the installer,
        which (like the real one) copies the package's files over the app and writes the list of them."""
        def run(argv, **kw):
            self.events.append(argv[0] if argv[0] != "powershell" or "-File" not in argv else "installer")
            if "-File" in argv or (argv and argv[0] == "/bin/bash"):
                self.events[-1] = "installer"
                installer = Path(argv[argv.index("-File") + 1] if "-File" in argv else argv[1])
                if not installer_ok:
                    return subprocess.CompletedProcess(argv, 1, "it went wrong\n", "")
                listed = []
                for path in installer.parent.rglob("*"):
                    if path.is_file() and path.name not in ("install.ps1", "install.sh"):
                        name = path.relative_to(installer.parent).as_posix()
                        (self.app / name).parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(path, self.app / name)
                        listed.append(name)
                if installs_version:
                    (self.app / "VERSION").write_text(installs_version, "utf-8")
                (self.app / ".jarvis-files").write_text("\n".join(sorted(listed)) + "\n", "utf-8")
                return subprocess.CompletedProcess(argv, 0, "Installed.\n", "")
            return subprocess.CompletedProcess(argv, 0, "", "")         # (no JARVIS process is running here)
        return run

    def popen(self, argv, **kw):
        self.events.append(("start", tuple(argv)))

    def alive(self):
        return self.answers.pop(0) if self.answers else False

    def update(self, package, sha, version="0.1.4", start="background", **fake):
        return helper.run_update(package, sha, version, self.app, self.state, start, run=self.run_fake(**fake), popen=self.popen,
                                 alive=self.alive, pause=lambda s: None, wait_seconds=0.05)


class TestOneAtATime(HelperCase):
    def test_the_second_helper_changes_nothing(self):
        package, sha = self.package()
        first = helper.Turn(self.state, "0.1.4")
        self.assertTrue(first.take())
        self.assertEqual(json.loads((self.state / "update-running.json").read_text("utf-8"))["pid"], os.getpid())
        before = (self.state / "update-status.json").read_bytes()
        with mock.patch.object(helper, "run_update", side_effect=AssertionError("a second updater")), mock.patch.object(helper, "Sign", side_effect=AssertionError("a second window")), \
                mock.patch.object(helper.time, "sleep"):
            self.assertEqual(helper.main(["--package", str(package), "--sha256", sha, "--version", "0.1.4", "--app-dir", str(self.app), "--state", str(self.state), "--start", "window"]), 0)
        self.assertEqual((self.state / "update-status.json").read_bytes(), before)
        self.assertFalse((self.state / "update-failed.json").exists(), "nor does it count as an update that failed")
        self.assertEqual(helper.opened(self.state), "window", "but how its owner opened JARVIS is passed on")
        first.done()
        self.assertFalse((self.state / "update-running.json").exists())
        self.assertTrue(helper.Turn(self.state, "0.1.4").take(tries=1), "free again")

    def test_a_helper_that_was_killed_leaves_the_turn_free(self):
        code = f"import sys, time; sys.path.insert(0, {str(Path(helper.__file__).parents[1])!r}); from jcc import update_helper as h; from pathlib import Path; " \
               f"print(h.Turn(Path({str(self.state)!r}), '0.1.4').take(), flush=True); t = h.Turn(Path({str(self.state)!r}), '0.1.4'); time.sleep(60)"
        code = code.replace("print(h.Turn(", "k = h.Turn(").replace(".take(), flush=True)", "; print(k.take(), flush=True)", 1)
        other = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(other.stdout.readline().strip(), "True")
            self.assertFalse(helper.Turn(self.state, "0.1.4").take(tries=1), "it works")
        finally:
            other.kill()
            other.wait()
            other.stdout.close()
        turn = helper.Turn(self.state, "0.1.4")
        self.assertTrue(turn.take(), "killed: the next one may")
        turn.done()

    def test_jarvis_may_open_again_only_when_its_files_are_in_place_and_as_its_owner_opened_it(self):
        package, sha = self.package()
        turn = helper.Turn(self.state, "0.1.4")
        self.assertTrue(turn.take())
        (self.state / "update-opened").write_text("window", "utf-8")
        self.answers = [False, True]
        seen = []
        popen = lambda argv, **kw: seen.append((argv, helper.installed_version(self.app), (self.state / "update-running.json").exists()))  # noqa: E731
        result = helper.run_update(package, sha, "0.1.4", self.app, self.state, "background", run=self.run_fake(), popen=popen, alive=self.alive,
                                   pause=lambda s: None, wait_seconds=0.05, turn=turn)
        self.assertTrue(result["ok"], result)
        self.assertEqual([(version, running) for _, version, running in seen], [("0.1.4", False)])
        self.assertNotIn("--background", seen[0][0], "it was opened meanwhile: with its window")

    def test_a_version_that_failed_is_noted_before_the_old_one_starts(self):
        package, sha = self.package()
        noted = []
        popen = lambda argv, **kw: noted.append((self.state / "update-failed.json").exists())  # noqa: E731
        helper.run_update(package, sha, "0.1.4", self.app, self.state, "window", run=self.run_fake(installer_ok=False), popen=popen, alive=self.alive,
                          pause=lambda s: None, wait_seconds=0.05)
        self.assertEqual(noted, [True], "or it would install the same one again")


@unittest.skipUnless(os.name == "nt", "Windows' own list of programs")
class TestASlowComputer(unittest.TestCase):
    def test_jarvis_is_found_when_powershell_takes_too_long(self):
        from jcc import shutdown
        def slow(command, **_):
            raise subprocess.TimeoutExpired(command, 30)
        rows = [{"pid": 11, "name": "pythonw.exe", "ours": True}, {"pid": 12, "name": "pythonw.exe", "ours": False},
                {"pid": 13, "name": "JARVIS.exe", "ours": True}, {"pid": os.getpid(), "name": "python.exe", "ours": True}]
        before = list(sys.path)
        with mock.patch.object(shutdown, "_asked_of_windows", lambda: rows):
            self.assertEqual(helper.jarvis_processes(Path(shutdown.ROOT), slow), [11], "its own Python, neither another program nor this updater")
        self.assertEqual(sys.path, before)


class TestItsWindow(HelperCase):
    def sign(self, wanted):
        self.shown = []
        for name in ("update_sign.ps1", "update_sign.js"):
            (self.app / "jcc" / name).write_text("the window", "utf-8")
        (self.app / "jcc" / "static").mkdir(exist_ok=True)
        (self.app / "jcc" / "static" / "logo.png").write_bytes(b"png")
        sign = helper.Sign(self.app, self.state, "0.1.4", wanted, popen=lambda argv, **kw: self.shown.append((argv, kw)) or mock.Mock())
        self.addCleanup(sign.close)
        return sign

    def test_it_shows_at_once_when_its_owner_waits_and_runs_outside_jarvis(self):
        sign = self.sign(True)
        sign.thread.join(5)
        (argv, options), = self.shown
        self.assertIn("0.1.4", argv)
        self.assertNotIn(str(self.app), " ".join(argv) + options["cwd"], "nothing of the folder that is being replaced")
        self.assertTrue((self.state / "update-sign").exists())
        sign.close()
        self.assertFalse((self.state / "update-sign").exists(), "the window goes when this file does")
        self.assertFalse(sign.folder.exists())

    def test_the_installer_waits_for_it_but_never_for_long(self):
        sign = self.sign(True)
        sign.thread.join(5)
        sign.program.poll.return_value = None
        began = time.time()
        sign.seen(0.5)
        self.assertGreaterEqual(time.time() - began, 0.5, "it is still coming")
        self.assertLess(time.time() - began, 3, "and the update goes on without it")
        sign.program.poll.return_value = 1
        began = time.time()
        sign.seen(5)
        (self.state / "update-sign").write_text("shown", "utf-8")
        sign.program.poll.return_value = None
        sign.seen(5)
        self.assertLess(time.time() - began, 3, "nothing to wait for: it ended, or it is on the screen")
        self.sign(False).seen(5)

    def test_in_the_background_it_shows_only_once_jarvis_is_opened(self):
        sign = self.sign(False)
        time.sleep(0.5)
        self.assertEqual(self.shown, [])
        (self.state / "update-opened").write_text("window", "utf-8")
        sign.thread.join(5)
        self.assertEqual(len(self.shown), 1)


class TestAnUpdate(HelperCase):
    def test_it_installs_keeps_the_owners_files_and_starts_jarvis_again(self):
        package, sha = self.package()
        self.answers = [False, True]                    # stopped; then the new version answers
        result = self.update(package, sha)
        self.assertTrue(result["ok"], result)
        self.assertEqual((self.app / "VERSION").read_text("utf-8").strip(), "0.1.4")
        self.assertEqual((self.app / "jcc" / "added.py").read_text("utf-8"), "y = 2\n")
        self.assertIn("vault = 'mine'", (self.app / "config" / "local.toml").read_text("utf-8"), "the owner's settings are kept")
        self.assertEqual((self.app / "my notes.txt").read_text("utf-8"), "the owner's own file")
        started = [e for e in self.events if isinstance(e, tuple)]
        self.assertEqual(len(started), 1)
        self.assertIn("--background", started[0][1])
        self.assertEqual(self.events.index("installer") > 0, True, "JARVIS was stopped before the installer ran")
        written = json.loads((self.state / "update-result.json").read_text("utf-8"))
        self.assertEqual((written["ok"], written["from"], written["version"]), (True, "0.1.3", "0.1.4"))
        status = json.loads((self.state / "update-status.json").read_text("utf-8"))
        self.assertNotIn("ready", status, "the update is no longer waiting")
        self.assertEqual(len(list((self.state / "update-backups").glob("*.zip"))), 1, "a copy of the old version was kept")
        self.assertIn("installed and answering", (self.state / "update.log").read_text("utf-8"))

    def test_a_new_version_that_does_not_start_is_replaced_by_the_old_one(self):
        package, sha = self.package()
        self.answers = [False]                          # stopped, and then nothing ever answers
        result = self.update(package, sha)
        self.assertEqual((result["ok"], result["rolled_back"]), (False, True))
        self.assertIn("did not answer", result["problem"])
        self.assertEqual((self.app / "VERSION").read_text("utf-8").strip(), "0.1.3", "the old version is back")
        self.assertEqual((self.app / "jcc" / "__init__.py").read_text("utf-8"), "OLD = True\n")
        self.assertTrue((self.app / "jcc" / "gone.py").exists(), "a file the new version dropped is back too")
        self.assertFalse((self.app / "jcc" / "added.py").exists(), "and a file only the new version had is gone")
        self.assertEqual((self.app / "my notes.txt").read_text("utf-8"), "the owner's own file", "the owner's own file is never touched")
        self.assertEqual(len([e for e in self.events if isinstance(e, tuple)]), 2, "started once as new, once as old")
        self.assertEqual(json.loads((self.state / "update-failed.json").read_text("utf-8")), ["0.1.4"], "not tried by itself again")

    def test_an_installer_that_fails_leaves_the_old_version(self):
        package, sha = self.package()
        result = self.update(package, sha, installer_ok=False)
        self.assertEqual((result["ok"], result["rolled_back"]), (False, True))
        self.assertIn("installer stopped", result["problem"])
        self.assertEqual((self.app / "VERSION").read_text("utf-8").strip(), "0.1.3")

    def test_the_wrong_version_after_installing_counts_as_a_failure(self):
        package, sha = self.package()
        result = self.update(package, sha, installs_version="0.1.2")
        self.assertFalse(result["ok"])
        self.assertIn("not 0.1.4", result["problem"])
        self.assertEqual((self.app / "VERSION").read_text("utf-8").strip(), "0.1.3")

    def test_a_package_changed_after_it_was_checked_is_not_installed_and_nothing_is_stopped(self):
        package, sha = self.package()
        with package.open("ab") as handle:
            handle.write(b"tampered")
        result = self.update(package, sha)
        self.assertFalse(result["ok"])
        self.assertIn("no longer matches", result["problem"])
        self.assertNotIn("installer", self.events)
        self.assertFalse((self.state / "update-backups").exists(), "nothing was touched")
        self.assertEqual((self.app / "VERSION").read_text("utf-8").strip(), "0.1.3")

    def test_a_package_that_would_write_outside_its_folder_is_refused(self):
        package, sha = self.package(broken_paths=True)
        result = self.update(package, sha)
        self.assertFalse(result["ok"])
        self.assertIn("outside its folder", result["problem"])
        self.assertFalse((self.tmp / "outside.txt").exists())
        self.assertEqual((self.app / "VERSION").read_text("utf-8").strip(), "0.1.3")

    def test_only_the_last_three_copies_are_kept(self):
        for n in range(5):
            helper.backup(self.app, self.state, f"0.1.{n}")
            for made in (self.state / "update-backups").glob("*.zip"):
                os.utime(made)
        self.assertLessEqual(len(list((self.state / "update-backups").glob("*.zip"))), 3)

    def test_the_installer_is_run_quietly_as_an_upgrade_keeping_earlier_choices(self):
        installer = self.tmp / "install.ps1"
        argv = helper.installer_argv(installer, self.app)
        self.assertIn(str(self.app), argv)
        if os.name == "nt":
            self.assertEqual([a for a in argv if a.startswith("-") and a not in ("-NoProfile", "-ExecutionPolicy", "-File", "-InstallDir")],
                             ["-Quiet", "-NoObsidian", "-NoShortcuts"])
            startup = self.tmp / "Startup" / "JARVIS (background).lnk"
            startup.parent.mkdir()
            startup.write_bytes(b"lnk")
            (self.app / ".shortcuts").write_text(f"C:\\x\\JARVIS.lnk\r\n{startup}\r\n", "utf-8")
            self.assertIn("-Autostart", helper.installer_argv(installer, self.app), "it starts at sign-in now: it still will")
            startup.unlink()
            self.assertNotIn("-Autostart", helper.installer_argv(installer, self.app),
                             "the owner deleted the Startup shortcut: an update must not put it back, though .shortcuts still names it")
        else:
            self.assertIn("--quiet", argv)
            self.assertTrue("--login" in argv or "--no-login" in argv)


if __name__ == "__main__":
    unittest.main()
