"""JARVIS's own small browser for a Mac without one (jcc/ownbrowser.py), and the private pipe on systems other than Windows."""
import os
import stat
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from jcc import ownbrowser, system, tryout, webview


def archive(path: Path, rows) -> None:
    with zipfile.ZipFile(path, "w") as pack:
        for name, mode, data in rows:
            row = zipfile.ZipInfo(name)
            row.external_attr = mode << 16
            pack.writestr(row, data)


class TestFetching(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.place = Path(held.name) / "browser"
        self.addCleanup(ownbrowser._job.clear)

    def get(self, url, size, digest, to, step):
        self.asked = url
        folder = "chrome-headless-shell-" + ownbrowser.FILES[ownbrowser._chip()][0]
        archive(to, [(f"{folder}/chrome-headless-shell", 0o100755, b"program"), (f"{folder}/icudtl.dat", 0o100644, b"data")])
        step(size)

    def finish(self, **more):
        ownbrowser.fetch(self.place, **more)
        ownbrowser._job["thread"].join(10)
        return ownbrowser.progress(self.place)

    def test_it_is_fetched_once_and_an_older_one_goes(self):
        (self.place / "100.0.0.1").mkdir(parents=True)
        self.assertTrue(self.finish(get=self.get)["ready"])
        self.assertTrue(self.asked.startswith("https://storage.googleapis.com/chrome-for-testing-public/" + ownbrowser.VERSION))
        self.assertEqual([p.name for p in self.place.iterdir()], [ownbrowser.VERSION])
        program = Path(ownbrowser.present(self.place))
        self.assertEqual(program.read_bytes(), b"program")
        if os.name != "nt":
            self.assertTrue(program.stat().st_mode & stat.S_IXUSR)
        self.assertTrue(ownbrowser.fetch(self.place, get=lambda *a: self.fail("fetched again"))["ready"])

    def test_a_file_that_is_not_the_known_one_is_not_kept(self):
        class Answer:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

            def read(self, _):
                data, self.data = getattr(self, "data", b"something else"), b""
                return data
        with mock.patch.object(ownbrowser.urllib.request, "urlopen", lambda *a, **k: Answer()):
            told = self.finish()
        self.assertFalse(told["ready"])
        self.assertIn("known file", told["error"])
        self.assertEqual(list(self.place.iterdir()), [])

    def test_an_archive_never_writes_outside_its_folder(self):
        self.place.mkdir()
        for name, mode in (("../out", 0o100644), ("link", 0o120777)):
            archive(self.place / "a.zip", [(name, mode, b"x")])
            with self.assertRaises(OSError):
                ownbrowser.unpack(self.place / "a.zip", self.place / "new")
        self.assertFalse((self.place / "out").exists())


class TestOnAMac(unittest.TestCase):
    def test_the_panel_says_that_a_browser_is_on_its_way(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        view = webview.WebView(mock.Mock(state_dir=Path(held.name)), mock.Mock())
        with mock.patch.object(system, "PLATFORM", "darwin"), mock.patch.object(webview, "find_browser", lambda: None), \
                mock.patch.object(ownbrowser, "fetch", lambda: {"ready": False, "part": 0.4, "error": ""}), \
                self.assertRaisesRegex(ValueError, "40 percent"):
            view.start()

    def test_a_page_can_be_tried_without_any_browser_there_yet(self):
        with mock.patch.object(system, "PLATFORM", "darwin"):
            self.assertTrue(tryout.can_open())

    def test_command_and_a_letter_are_said_as_what_they_mean(self):
        view, sent = webview.WebView(mock.Mock(), mock.Mock()), []
        view.call = lambda method, params, **more: sent.append(params)
        view._copied = lambda: sent.append("copied")
        with mock.patch.object(system, "PLATFORM", "darwin"):
            view.inputs([{"t": "keyDown", "key": key, "m": m} for key, m in (("a", 4), ("Z", 12), ("a", 2), ("c", 4))])
        self.assertEqual(sent[0]["commands"], ["selectAll"])
        self.assertEqual(sent[1]["commands"], ["redo"])
        self.assertNotIn("commands", sent[2])
        self.assertEqual(sent[3], "copied")


@unittest.skipIf(os.name == "nt", "Windows hands the pipe over another way")
class TestThePipeElsewhere(unittest.TestCase):
    def test_the_browser_gets_its_two_ends_and_nothing_else(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        program = Path(held.name) / "a browser"
        program.write_text("#!" + sys.executable + "\n"
                           "import json, os, sys\n"
                           "fds = []\n"
                           "for n in range(3, 64):\n"
                           "    try:\n        os.fstat(n); fds.append(n)\n    except OSError:\n        pass\n"
                           "raw = b''\n"
                           "while not raw.endswith(b'\\0'):\n    raw += os.read(3, 100)\n"
                           "asked = json.loads(raw[:-1])\n"
                           "os.write(4, json.dumps({'id': asked['id'], 'result': {'fds': fds, 'argv': sys.argv[1:]}}).encode() + b'\\0')\n"
                           "os.read(3, 100)\n", "utf-8")
        program.chmod(0o755)
        proc, pipe = webview.start_browser(str(program), ["--one", "two words"])
        try:
            told = pipe.call("Any.thing", timeout=10)
        finally:
            pipe.close()
        self.assertEqual(told["argv"], ["--headless=new", "--remote-debugging-pipe", "--one", "two words"])
        self.assertEqual(told["fds"], [3, 4])
        self.assertEqual(proc.wait(10), 0)          # (it ends when the pipe closes)


if __name__ == "__main__":
    unittest.main()
