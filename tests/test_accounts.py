"""Accounts (jcc/accounts.py): signed in with your own Claude or ChatGPT account, as the tools themselves say. The real
tools are never run here: what they answer is stood in for."""
import subprocess
import sys
import tempfile
import textwrap
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from jcc import accounts


class TestWhatTheToolsSay(unittest.TestCase):
    def test_claude_code(self):
        said = '{\n  "loggedIn": true,\n  "authMethod": "claude.ai",\n  "apiProvider": "firstParty"\n}'
        self.assertEqual(accounts.read(said, "claude", 0), {"signed_in": True, "how": "with your Claude account"})
        self.assertEqual(accounts.read('{"loggedIn": false}', "claude", 1)["signed_in"], False)
        self.assertEqual(accounts.read("not json at all", "claude", 0), {"signed_in": False, "how": "", "unread": True})

    def test_codex(self):
        self.assertEqual(accounts.read("Logged in using ChatGPT\n", "codex", 0), {"signed_in": True, "how": "with your ChatGPT account"})
        self.assertEqual(accounts.read("Logged in using an API key - sk-...\n", "codex", 0)["how"], "with an API key")
        self.assertFalse(accounts.read("Not logged in\n", "codex", 1)["signed_in"])

    def test_status_asks_each_installed_tool_and_never_one_that_is_missing(self):
        cfg = types.SimpleNamespace(agents={})
        ran = []
        with mock.patch.object(accounts, "_program", lambda cfg, ident: "C:/tools/claude.exe" if ident == "claude" else ""), \
                mock.patch.object(accounts, "_run", lambda argv, seconds=20, env=None: (ran.append(argv), (0, '{"loggedIn": true, "authMethod": "claude.ai"}'))[1]):
            accounts._CACHE.clear()
            rows = {r["id"]: r for r in accounts.status(cfg, fresh=True)}
        self.assertEqual((rows["claude"]["installed"], rows["claude"]["signed_in"]), (True, True))
        self.assertEqual((rows["codex"]["installed"], rows["codex"]["signed_in"]), (False, False))
        self.assertIn("Install the Codex CLI", rows["codex"]["install"])
        self.assertEqual(ran, [["C:/tools/claude.exe", "auth", "status", "--json"]], "only the installed one, with its own status command")

    def test_only_the_account_being_waited_for_is_asked(self):
        ran, answers = [], ["Not logged in", "Logged in using ChatGPT"]
        with mock.patch.object(accounts, "_program", lambda cfg, ident: ident + ".exe"), \
                mock.patch.object(accounts, "_run", lambda argv, seconds=20, env=None: (ran.append(argv[0]), (0, answers.pop(0)))[1]):
            seen = [accounts.status(types.SimpleNamespace(agents={}), fresh=True, only="codex") for _ in range(2)]
        self.assertEqual([[(r["id"], r["signed_in"]) for r in rows] for rows in seen], [[("codex", False)], [("codex", True)]])
        self.assertEqual(ran, ["codex.exe", "codex.exe"], "Claude is not started each time")
        with self.assertRaises(ValueError):
            accounts.status(types.SimpleNamespace(agents={}), only="something-else")

    def go(self, script: str, install: str = "", signed_in: bool = True):
        """A sign-in with a small Python program standing in for the tool; what it was asked, and how it went."""
        cfg, asked = types.SimpleNamespace(agents={}), []
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        tool = Path(folder.name) / "tool.py"
        tool.write_text(textwrap.dedent(script), "utf-8")
        real = subprocess.Popen

        def start(argv, **kw):
            if argv[0] == "taskkill":
                return real(argv, **kw)
            asked.append((list(argv), kw))
            return real([sys.executable, "-u", str(tool)], **kw)
        there = {"yes": not install}

        def program(cfg, ident):
            return "C:/tools/codex.exe" if there["yes"] else ""
        for patch in (mock.patch.object(accounts, "_program", program), mock.patch.object(accounts.subprocess, "Popen", start),
                      mock.patch.object(accounts, "_run", lambda argv, seconds=20, env=None: (0, "Logged in using ChatGPT") if signed_in else (1, "Not logged in"))):
            patch.start()
            self.addCleanup(patch.stop)
        accounts._SIGNING.clear()
        self.addCleanup(accounts.stop_all)
        self.there = there
        (accounts.install if install else accounts.sign_in)(cfg, "codex")
        return asked

    def until(self, state: str) -> dict:
        for _ in range(400):
            seen = accounts.progress("codex")
            if seen["state"] == state:
                return seen
            time.sleep(0.025)
        self.fail(f"it never came to {state}: {accounts.progress('codex')}")

    def test_signing_in_runs_the_tools_own_sign_in_without_a_window(self):
        asked = self.go("""
            import sys
            print("If your browser did not open, navigate to:")
            print("https://auth.openai.com/oauth/authorize?state=abc")
            sys.stdin.readline()
            """)
        seen = self.until("waiting")
        self.assertTrue(seen["page"])
        self.assertNotIn("auth.openai.com", str(seen), "the address is not handed to the page")
        argv, how = asked[0]
        self.assertEqual(argv, ["C:/tools/codex.exe", "login"])
        self.assertEqual(how["creationflags"], accounts.system.no_window())
        with mock.patch("webbrowser.open") as opened:
            accounts.open_page("codex")
        opened.assert_called_once_with("https://auth.openai.com/oauth/authorize?state=abc")
        accounts._SIGNING["codex"].answer("")
        self.assertEqual(self.until("done")["why"], "")
        with self.assertRaises(ValueError):
            accounts.open_page("codex")

    def test_a_sign_in_that_was_not_finished_says_so(self):
        self.go("print('https://auth.openai.com/oauth/authorize?x=1')", signed_in=False)
        self.assertIn("closed before it was done", self.until("failed")["why"])

    def test_it_can_be_stopped(self):
        self.go("import time; print('https://auth.openai.com/oauth/authorize?x=1'); time.sleep(60)")
        self.until("waiting")
        accounts.stop("codex")
        self.until("stopped")

    def test_a_code_the_page_shows_is_passed_on(self):
        self.go("""
            import sys
            sys.stdout.write("visit https://auth.openai.com/x Paste code here if prompted > "); sys.stdout.flush()
            sys.exit(0 if sys.stdin.readline().strip() == "abc#1" else 3)
            """)
        for _ in range(200):
            if accounts.progress("codex")["code"]:
                break
            time.sleep(0.025)
        self.assertTrue(accounts.progress("codex")["code"])
        for bad in ("", "a\nb"):
            with self.assertRaises(ValueError):
                accounts.give_code("codex", bad)
        accounts.give_code("codex", " abc#1 ")
        self.until("done")

    @unittest.skipUnless(accounts.system.kind() in accounts.INSTALLERS["codex"], "no maker's installer here")
    def test_installing_first(self):
        asked = self.go("print('https://auth.openai.com/oauth/authorize?x=1 ')", install="yes")
        why = self.until("failed")["why"]                       # (the stand-in installs nothing)
        self.assertIn("could not be installed", why)
        self.assertNotIn("http", why)
        self.assertIn("chatgpt.com/codex/install", " ".join(asked[0][0]))
        self.assertEqual(asked[0][1]["env"]["CODEX_NON_INTERACTIVE"], "1")
        self.assertEqual(asked[0][1]["creationflags"], accounts.system.no_window())

    @unittest.skipUnless(sys.platform == "win32", "Windows")
    def test_an_installer_finds_the_tools_of_windows_before_gits(self):
        with mock.patch.dict("os.environ", {"PATH": r"C:\Program Files\Git\usr\bin"}):
            first, *rest = accounts._installer_env()["PATH"].split(";")
        self.assertTrue((Path(first) / "tar.exe").is_file(), first)
        self.assertEqual(rest, [r"C:\Program Files\Git\usr\bin"])

    def test_only_a_makers_own_page_counts(self):
        self.assertEqual(accounts._page("go to https://evil.example/auth?a=1 now"), "")
        self.assertEqual(accounts._page("go to https://claude.ai.evil.example/auth now"), "")
        self.assertEqual(accounts._page("https://claude.ai/oauth/auth"), "", "not all of it has come yet")
        self.assertEqual(accounts._page("\x1b[1mhttps://claude.ai/oauth/authorize?a=1\x1b[0m\n"), "https://claude.ai/oauth/authorize?a=1")

    def test_what_cannot_be_signed_in_to(self):
        cfg = types.SimpleNamespace(agents={})
        for ask in (accounts.sign_in, accounts.install):
            with self.assertRaises(ValueError):
                ask(cfg, "something-else")
        with self.assertRaises(ValueError):
            accounts.progress("something-else")
        with mock.patch.object(accounts, "_program", lambda cfg, ident: ""):
            with self.assertRaises(ValueError) as said:
                accounts.sign_in(cfg, "claude")
        self.assertIn("Install Claude Code", str(said.exception))


if __name__ == "__main__":
    unittest.main()
