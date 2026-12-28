"""A copy of the source code never opens the data of the JARVIS that is installed on the same computer."""
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from jcc import config, desktop

ROOT = Path(__file__).resolve().parents[1]


class TestKeepApart(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.source, self.installed, self.real = self.home / "clone", self.home / "installed", self.home / "data" / "JarvisCommand"
        for place in (self.source / ".git", self.installed, self.real):
            place.mkdir(parents=True)
        (self.installed / ".jarvis-files").write_text("", "utf-8")
        for patch in (mock.patch.object(config, "data_home", lambda: self.home / "data"),
                      mock.patch.object(config, "installed_copy", lambda: self.there), mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop(config.REAL_DATA, None)
        self.there = self.installed

    def ask(self, root, state=None):
        return config.not_ours(types.SimpleNamespace(state_dir=state or self.real), root)

    def test_a_copy_of_the_source_is_refused_the_real_data_and_told_what_to_do(self):
        said = self.ask(self.source)
        for part in ("not started", "JCC_STATE_DIR", "JCC_REAL_DATA=1", str(self.source)):
            self.assertIn(part, said)
        worktree = self.home / "worktree"
        worktree.mkdir()
        (worktree / ".git").write_text("gitdir: elsewhere", "utf-8")       # (a worktree has a file there, not a folder)
        self.assertTrue(self.ask(worktree))
        self.assertTrue(self.ask(self.source, self.real / ".." / "JarvisCommand"), "the same folder, written another way")

    def test_everything_else_starts_as_before(self):
        self.assertEqual(self.ask(self.installed), "", "the installed JARVIS, and so its updater")
        self.assertEqual(self.ask(self.source, self.home / "own"), "", "a copy with data of its own")
        os.environ[config.REAL_DATA] = "1"
        self.assertEqual(self.ask(self.source), "", "asked for in so many words")
        del os.environ[config.REAL_DATA]
        self.there = None
        self.assertEqual(self.ask(self.source), "", "run from source, with none installed: the data is its own")

    def test_nothing_is_written_or_started_when_it_is_refused(self):
        cfg = types.SimpleNamespace(state_dir=self.real)
        with mock.patch.object(desktop, "load", lambda: cfg), mock.patch.object(desktop, "not_ours", lambda _: "not yours"), \
             mock.patch.object(desktop, "ready", side_effect=AssertionError("looked further")), mock.patch("builtins.print") as said:
            self.assertEqual(desktop.main(service=True), 1)
            self.assertEqual(json.loads(desktop.where()), {"refused": "not yours"})
        said.assert_called_once_with("not yours", flush=True)
        self.assertEqual(list(self.real.iterdir()), [])

    def test_every_part_that_can_be_started_by_itself_asks_first(self):
        """Each really started, as a program, from a copy that has a .git, beside an installed one, all in a throwaway home."""
        if not (ROOT / ".git").exists():
            self.skipTest("this copy has no .git")
        usual = self.home / ("Programs/JARVIS" if os.name == "nt" else "Applications/JARVIS")
        usual.mkdir(parents=True)
        (usual / ".jarvis-files").write_text("", "utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith("JCC_")}
        env.update(LOCALAPPDATA=str(self.home), HOME=str(self.home), XDG_DATA_HOME=str(self.home), PYTHONPATH=str(ROOT), JCC_NO_LOCAL_CONFIG="1", JCC_NO_CREDMAN="1")
        runs = [subprocess.Popen([sys.executable, "-m", *part], cwd=ROOT, env=env, text=True, encoding="utf-8", errors="replace",
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                for part in (["jcc", "gui", "--no-browser", "--port", "1"], ["jcc", "watch"], ["jcc.desktop", "--service"], ["jcc.desktop", "--where"],
                             ["jcc.maintenance"], ["jcc.local_history"], ["jcc.cloud_memory"], *([["jcc.tray"]] if os.name == "nt" else []))]
        for run in runs:
            try:
                said = run.communicate(timeout=60)[0]
            except subprocess.TimeoutExpired:
                run.kill()
                self.fail("it started: " + " ".join(run.args))
            self.assertIn("so it was not started", said, run.args)
        self.assertFalse((self.home / "JarvisCommand").exists(), "nothing was written")


if __name__ == "__main__":
    unittest.main()
