"""The assistant's tools on a Mac (and what Linux has), with the Mac stood in for: a fake subprocess.run and Popen record
what would have been run, and jcc.system.PLATFORM says which system it is. These run on any system."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jcc import desktop, mac, quick, reminders, system, voice_tools
from tests.helpers import EngineTestCase


class Recorder:
    """Stands in for subprocess.run and subprocess.Popen. `answers` maps the program's name to what it prints."""

    def __init__(self, answers=None, codes=None):
        self.calls, self.answers, self.codes = [], answers or {}, codes or {}

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw))
        name = Path(str(argv[0])).name
        return subprocess.CompletedProcess(argv, self.codes.get(name, 0), self.answers.get(name, ""), "")

    @property
    def argvs(self):
        return [argv for argv, _ in self.calls]


class OnAMac(unittest.TestCase):
    platform = "darwin"

    def setUp(self):
        self.run = Recorder({"osascript": "35\n", "pbpaste": "copied words"})
        # (undone as cleanups, last one first: a test that stands in for the same thing again is then undone before these)
        for patch in (mock.patch.object(system, "PLATFORM", self.platform), mock.patch("subprocess.run", self.run),
                      mock.patch("subprocess.Popen", self.run)):
            patch.start()
            self.addCleanup(patch.stop)

    def toolbox(self, opened=""):
        self.asked = []

        def service(op, payload):
            self.asked.append((op, payload))
            if op == "do":
                return {"opened": opened}
            return {"ok": True, "permit": "p"} if op == "gate" else {}
        controls = type("NoControls", (), {"call": lambda self, payload, timeout=10: {}, "close": lambda self: None})()
        box = voice_tools.Toolbox(None, service, None, controls)
        box.state_dir = Path(tempfile.mkdtemp(prefix="jcc-mac-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(box.state_dir, ignore_errors=True))
        return box


class TestCertificates(unittest.TestCase):
    """python.org's Python for macOS has no trusted certificates until its "Install Certificates" step: every secure web
    address then fails. The Mac's own list is used instead."""

    def run_it(self, cafile_there=False, own=True, platform="darwin", already=None):
        import collections
        import jcc
        import ssl
        paths = collections.namedtuple("Paths", "cafile capath")("/nowhere/cert.pem" if not cafile_there else __file__, "/nowhere/certs")
        env = {} if already is None else {"SSL_CERT_FILE": already}
        real_isfile = os.path.isfile
        with mock.patch.dict(os.environ, env, clear=False), mock.patch("sys.platform", platform), \
                mock.patch.object(ssl, "get_default_verify_paths", lambda: paths), \
                mock.patch("os.path.isfile", lambda path: own if path == "/etc/ssl/cert.pem" else real_isfile(path)):
            if already is None:
                os.environ.pop("SSL_CERT_FILE", None)
            said = jcc.trust_store()
            return said, os.environ.get("SSL_CERT_FILE")

    def test_the_macs_own_list_is_used_where_python_has_none(self):
        self.assertEqual(self.run_it(), ("/etc/ssl/cert.pem", "/etc/ssl/cert.pem"))

    def test_nothing_is_changed_where_it_is_not_needed(self):
        self.assertEqual(self.run_it(cafile_there=True), ("", None), "Python has its own list (Homebrew's Python, or after Install Certificates)")
        self.assertEqual(self.run_it(platform="win32"), ("", None))
        self.assertEqual(self.run_it(own=False), ("", None), "a Mac without the file: nothing to point at")
        self.assertEqual(self.run_it(already="/my/own.pem"), ("", "/my/own.pem"), "the owner's own choice stays")


class TestTheToolsOffered(OnAMac):
    def test_the_tools_that_work_in_other_apps_windows_are_offered_on_a_mac_with_its_own_keys(self):
        names = {tool["name"] for tool in voice_tools.offered(full=True)}
        self.assertTrue(voice_tools.WINDOW_TOOLS <= names, "working inside other apps' windows (the Mac's Accessibility interface)")
        self.assertIn("set_brightness", names)
        self.assertTrue({"play_show", "read_window", "do_steps"} <= names)
        self.assertNotIn("use_outlook", names)
        mail = next(tool for tool in voice_tools.offered(full=True) if tool["name"] == "send_email")["description"]
        self.assertIn("from the Mail app", mail)
        self.assertNotIn("PC", mail)
        keys = next(tool for tool in voice_tools.offered(full=True) if tool["name"] == "press_keys")
        self.assertIn("cmd+s", keys["description"])
        self.assertNotIn("win", keys["description"].replace("window", ""))
        for kept in ("open_app", "open_website", "open_file", "find_files", "run_command", "read_clipboard", "write_clipboard", "set_volume", "lock_pc", "media"):
            self.assertIn(kept, names)
        command = next(tool for tool in voice_tools.offered(full=True) if tool["name"] == "run_command")
        self.assertIn("zsh", command["description"])
        everyday = voice_tools.offered()
        more = next(tool for tool in everyday if tool["name"] == "more")
        self.assertNotIn("PowerShell", more["description"])

    def test_on_linux_a_window_tool_called_anyway_answers_with_one_sentence(self):
        with mock.patch.object(system, "PLATFORM", "linux"):
            names = {tool["name"] for tool in voice_tools.offered(full=True)}
            self.assertFalse(names & voice_tools.WINDOW_TOOLS, "no tool that works inside other apps' windows")
            self.assertNotIn("set_brightness", names)
            box = self.toolbox()
            for name, args in (("click", {"x": 1, "y": 2}), ("type_text", {"text": "hi"}), ("list_controls", {})):
                reply = voice_tools.handle(box, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
                self.assertTrue(reply["result"]["isError"])
                self.assertEqual(reply["result"]["content"][0]["text"], "Controlling other apps' windows is only available on Windows and macOS for now.")
            self.assertEqual(self.asked, [], "nothing was asked for or done")

    def test_on_a_mac_with_no_window_open_a_window_tool_says_so(self):
        """(In tests there is no real Mac to ask, which is what a Mac with nothing open looks like.)"""
        box = self.toolbox()
        reply = voice_tools.handle(box, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "list_controls", "arguments": {}}})
        self.assertTrue(reply["result"]["isError"])
        self.assertEqual(reply["result"]["content"][0]["text"], "No app window is open to work in. Use open_app or open_website first.")

    def test_on_windows_every_tool_is_still_offered(self):
        with mock.patch.object(system, "PLATFORM", "win32"):
            self.assertEqual({tool["name"] for tool in voice_tools.offered(full=True)}, voice_tools.NAMES)
            command = next(tool for tool in voice_tools.offered(full=True) if tool["name"] == "run_command")
            self.assertIn("PowerShell", command["description"])

    def test_linux_offers_less_and_says_so(self):
        with mock.patch.object(system, "PLATFORM", "linux"):
            names = {tool["name"] for tool in voice_tools.offered(full=True)}
            self.assertNotIn("open_app", names)
            self.assertNotIn("read_clipboard", names)
            self.assertIn("run_command", names)
            self.assertEqual(voice_tools.missing("set_volume"), "The volume is not available on Linux yet.")


class TestMacTools(OnAMac):
    def test_the_clipboard_goes_through_pbcopy_and_pbpaste(self):
        box = self.toolbox()
        self.assertEqual(box.write_clipboard("secret plan for bread"), "Copied. The user can paste it now.")
        argv, kw = self.run.calls[-1]
        self.assertEqual(argv, ["pbcopy"])
        self.assertEqual(kw["input"], "secret plan for bread")
        self.assertNotIn("secret plan", " ".join(" ".join(a) for a in self.run.argvs), "the text is never on a command line")
        self.assertEqual(box.read_clipboard(), "copied words")
        self.assertEqual(self.run.argvs[-1], ["pbpaste"])

    def test_the_volume_is_set_with_a_whole_number_only(self):
        box = self.toolbox()
        self.assertEqual(box.set_volume(40), "The volume is now 40 percent.")
        self.assertEqual(self.run.argvs[-1], ["osascript", "-e", "set volume output volume 40"])
        self.assertEqual(box.set_volume(250), "The volume is now 100 percent.")
        self.assertEqual(box.set_volume(), "The volume is 35 percent.")
        with self.assertRaises(voice_tools.Refused):
            box.set_volume('40" & do shell script "say hi')
        self.assertFalse(any("shell script" in " ".join(argv) for argv in self.run.argvs), "model text never reaches AppleScript")

    def test_media_keys(self):
        from jcc import macax
        box, pressed = self.toolbox(), []
        keyboard = mock.Mock(media_key=pressed.append)
        with mock.patch.object(macax, "mac", lambda: keyboard):
            for name in ("play_pause", "next", "previous"):
                self.assertEqual(box.media(name), "Done.")
            self.assertEqual(pressed, ["play_pause", "next", "previous"])
            keyboard.media_key = mock.Mock(side_effect=macax.NotAllowed(macax.ACCESSIBILITY))
            with self.assertRaises(voice_tools.Refused) as told:
                box.media("next")
            self.assertIn("Accessibility", str(told.exception))
        self.assertEqual(box.media("mute"), "Done.")
        self.assertEqual(self.run.argvs[-1], ["osascript", "-e", "set volume output muted not (output muted of (get volume settings))"])

    def test_locking_puts_the_screen_to_sleep(self):
        box = self.toolbox()
        self.assertEqual(box.lock_pc(), "Locked.")
        self.assertEqual(self.run.argvs[-1], ["pmset", "displaysleepnow"])

    def test_a_command_runs_in_zsh_as_one_argument(self):
        with mock.patch("jcc.system.os.path.exists", lambda path: path == "/bin/zsh"):
            code, _ = voice_tools.run_shell("echo hi; ls", None, 10)
        self.assertEqual(code, 0)
        self.assertEqual(self.run.argvs[-1], ["/bin/zsh", "-lc", "echo hi; ls"])

    def test_a_hostile_app_name_stays_one_argument_of_open(self):
        box = self.toolbox(opened="")
        hostile = 'Safari -a Terminal --args do shell script'
        box.open_app(hostile)
        self.assertIn(["open", "-a", hostile], self.run.argvs)
        self.run.calls.clear()
        self.assertIn("No app called", box.open_app("-n Terminal"))
        self.assertEqual(self.run.argvs, [], "a name that looks like an option is never passed to open")
        with self.assertRaises(ValueError):
            mac.open_app("--args")

    def test_a_hostile_path_is_opened_as_a_full_path(self):
        box = self.toolbox()
        folder = Path(tempfile.mkdtemp(prefix="jcc-open-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(folder, ignore_errors=True))
        target = folder / "-a Terminal.txt"
        target.write_text("x", "utf-8")
        self.assertTrue(box.open_file(str(target)).startswith("Opened"))
        argv = self.run.argvs[-1]
        self.assertEqual(argv[0], "open")
        self.assertEqual(len(argv), 2)
        self.assertTrue(Path(argv[1]).is_absolute() and not argv[1].startswith("-"))

    def test_files_are_found_with_spotlight_and_by_walking_when_it_finds_nothing(self):
        home = Path(tempfile.mkdtemp(prefix="jcc-home-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(home, ignore_errors=True))
        (home / "Documents" / "deep").mkdir(parents=True)
        (home / "Documents" / "deep" / "budget 2026.xlsx").write_text("x", "utf-8")
        (home / "Documents" / "notes.txt").write_text("x", "utf-8")
        spot = str(home / "Documents" / "deep" / "budget 2026.xlsx")
        self.run.answers["mdfind"] = spot + "\n" + str(home / "Library/Caches/budget.tmp") + "\n"
        self.assertEqual(mac.find_files("budget", home=home), [spot])
        self.assertEqual(self.run.argvs[-1], ["mdfind", "-onlyin", str(home), "-name", "budget"])
        self.run.answers["mdfind"] = ""
        self.assertEqual(mac.find_files("budget 2026", home=home), [spot], "found by walking the usual folders")
        with self.assertRaises(ValueError):
            mac.find_files("'")

    def test_installed_apps_are_read_from_the_app_folders(self):
        root = Path(tempfile.mkdtemp(prefix="jcc-apps-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        for name in ("Safari.app", "Visual Studio Code.app", "notes.txt"):
            (root / name).mkdir()
        self.assertEqual(mac.installed_apps([str(root)]), {"safari": str(root / "Safari.app"), "visual studio code": str(root / "Visual Studio Code.app")})

    def test_music_without_spotify_plays_on_youtube(self):
        for platform in ("darwin", "linux"):
            with mock.patch.object(system, "PLATFORM", platform), \
                    mock.patch("jcc.music.play_on_youtube", lambda query, *rest: f"Now playing on YouTube: {query}"):
                self.assertEqual(self.toolbox().play_music("Clair de Lune Debussy"), "Now playing on YouTube: Clair de Lune Debussy")

    def test_music_plays_in_spotify_and_spotify_says_so_itself(self):
        from jcc import music
        from tests.test_understanding import Keys, Windows
        windows, keys, said = Windows({5: ("Spotify Premium", "spotify")}), Keys(), iter(["", "", "Drake - One Dance"])
        with mock.patch.object(music, "spotify_now", lambda: next(said)):
            told = music.play("One Dance", "", windows, keys, pause=lambda seconds: None)
        self.assertEqual(told, 'Now playing in Spotify: "Drake - One Dance".')
        self.assertEqual(keys.done[0], {"action": "key", "keys": "cmd+k"})

    def test_what_spotify_answers(self):
        from jcc import music
        for out, code, meant in (("song Drake - One Dance\n", 0, "Drake - One Dance"), ("nothing\n", 0, ""), ("", 1, None), ("odd", 0, None)):
            self.assertEqual(music.spotify_now(lambda argv, **kw: subprocess.CompletedProcess(argv, code, out, "")), meant)

    def test_a_show_is_started_in_safari(self):
        from tests.test_understanding import Page, PAGE, Windows, control
        bar = [control("Edit", "Address", 700, 40, 900, 30)]
        page = Page([bar + [PAGE, control("Hyperlink", "Dark")], bar + [PAGE, control("Button", "Play")], bar + [PAGE, control("Button", "Pause")]])
        box, done = self.toolbox(), []
        box.win, box.uia = Windows({7: ("Netflix - Safari", "safari")}), page
        box._desktop = mock.Mock(perform=done.append)
        with mock.patch("jcc.voice_tools.time.sleep", lambda seconds: None):
            told = box.play_show("Dark", on="netflix")
        self.assertTrue(told.startswith('Now playing "Dark" on Netflix'), told)
        self.assertEqual(done[0], {"action": "key", "keys": "cmd+l"}, "in the tab that is already open")
        self.assertEqual(page.pressed, ["Dark", "Play"])


class TestQuickOnAMac(OnAMac, EngineTestCase):
    def setUp(self):
        EngineTestCase.setUp(self)
        OnAMac.setUp(self)
        self.cfg = __import__("jcc.config", fromlist=["load"]).load()

    def tearDown(self):
        OnAMac.tearDown(self)
        EngineTestCase.tearDown(self)

    def test_the_app_list_comes_from_the_app_folders_and_opens_with_open(self):
        with mock.patch.object(mac, "installed_apps", lambda: {"safari": "/Applications/Safari.app"}):
            apps = quick.Apps(self.cfg)
            apps.refresh(force=True)
        self.assertEqual(apps.find("safari"), ("safari", "/Applications/Safari.app"))
        quick.launch("/Applications/Safari.app")
        self.assertEqual(self.run.argvs[-1], ["open", "-a", "/Applications/Safari.app"])

    def test_built_in_places_open_the_macs_own_way(self):
        q = quick.Quick(self.cfg, quick.Apps(self.cfg), reminders.Reminders(self.cfg))
        q.act("run", quick.BUILT_IN["task manager"])
        self.assertEqual(self.run.argvs[-1], ["open", "-a", "Activity Monitor"])
        q.act("run", quick.BUILT_IN["downloads"])
        self.assertEqual(self.run.argvs[-1][0], "open")
        self.assertTrue(self.run.argvs[-1][1].endswith("Downloads"))
        q.act("run", quick.BUILT_IN["bluetooth settings"])
        self.assertEqual(self.run.argvs[-1], ["open", "-b", "com.apple.systempreferences"])

    def test_spoken_volume_and_unavailable_things_answer_plainly(self):
        q = quick.Quick(self.cfg, quick.Apps(self.cfg), reminders.Reminders(self.cfg))
        self.assertEqual(q.handle("volume up").say, "Louder.")
        self.assertIn(["osascript", "-e", "set volume output volume 65"], self.run.argvs)      # 35 and five steps of 6, as five presses of the key
        self.assertEqual(q.handle("show the desktop").say, "Done.")
        self.assertEqual(self.run.argvs[-1], ["open", "-a", "Mission Control", "--args", "1"])
        with mock.patch("jcc.winctl.brightness", lambda level: level):
            self.assertIn("50", q.handle("brightness 50").say)
        with mock.patch.object(system, "PLATFORM", "linux"):
            self.assertIn("not available on Linux", q.handle("show the desktop").say)
            self.assertIn("not available on Linux", q.handle("brightness 50").say)
        self.assertEqual(q.handle("lock the pc").say, "Locked.")
        self.assertEqual(self.run.argvs[-1], ["pmset", "displaysleepnow"])

    def test_a_page_is_reloaded_with_the_macs_key(self):
        done = []
        rows = [{"handle": 3, "title": "News - Safari"}]
        q = quick.Quick(self.cfg, quick.Apps(self.cfg), reminders.Reminders(self.cfg))
        with mock.patch("jcc.winctl.windows", lambda: rows), mock.patch("jcc.winctl.foreground", lambda: 3), \
                mock.patch("jcc.computer.real_desktop", lambda: mock.Mock(perform=done.append)):
            self.assertIsNotNone(q.handle("reload the page"))
        self.assertEqual(done[0], {"action": "key", "keys": "cmd+r"})


class TestTheWindowOnAMac(OnAMac, EngineTestCase):
    def setUp(self):
        EngineTestCase.setUp(self)
        OnAMac.setUp(self)

    def tearDown(self):
        OnAMac.tearDown(self)
        EngineTestCase.tearDown(self)

    def test_the_app_opens_in_a_chromium_window_of_its_own_and_starts_the_helper_that_listens(self):
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        with mock.patch.object(desktop, "ready", lambda: True), mock.patch.object(system, "browsers", lambda: [chrome]), \
                mock.patch("jcc.placement.screens", lambda: []):
            self.assertEqual(desktop.main(), 0)
        started = self.run.argvs
        self.assertEqual(sum("jcc.tray" in argv for argv in started), 1, 'the helper that listens for "Hey JARVIS" (on a Mac it has no icon)')
        helpers = [argv for argv in started if argv[1:2] == ["-m"]]
        self.assertTrue(helpers and all(argv[0] == system.background_python() for argv in helpers))
        window = next(argv for argv in started if Path(argv[0]) == Path(chrome))
        self.assertEqual(window[1], "--app=" + desktop.URL)
        self.assertTrue(any(part.startswith("--user-data-dir=") and part.endswith("window-profile") for part in window))

    def test_without_a_chromium_browser_the_default_browser_opens_it(self):
        opened = []
        with mock.patch.object(desktop, "ready", lambda: True), mock.patch.object(system, "browsers", lambda: []), \
                mock.patch("webbrowser.open", opened.append):
            self.assertEqual(desktop.main(), 0)
        self.assertEqual(opened, [desktop.URL])

    def test_could_not_start_is_an_alert_whose_text_is_never_applescript(self):
        hostile = 'JARVIS" & (do shell script "say hi") & "'
        with mock.patch("builtins.print"):
            desktop.tell(hostile)
        argv = self.run.argvs[-1]
        self.assertEqual(argv[0], "osascript")
        self.assertEqual(argv[-1], hostile, "the text is the script's argument")
        source = " ".join(argv[1:-1])
        self.assertNotIn("shell script", source)


if __name__ == "__main__":
    unittest.main()
