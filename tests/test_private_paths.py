"""However a path is written, a private note stays closed to an AI, and an ordinary one stays open (jcc/policy.py place)."""
import ctypes
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jcc import phone, policy, realfile
from jcc.voice_tools import Refused, Toolbox

WINDOWS = os.name == "nt"


class Vault(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.vault = self.base / "My vault"
        for rel, text in (("Private/Long diary name.md", "x"), ("Home/Doctor.md", "---\nprivate: true\n---\nx"), ("Notes/Shed.md", "wood")):
            path = self.vault / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, "utf-8")
        self.diary, self.doctor, self.shed = self.vault / "Private/Long diary name.md", self.vault / "Home/Doctor.md", self.vault / "Notes/Shed.md"
        self.ctx = policy.Context(vault=str(self.vault), state_dir=str(self.base / "state"), level="bypass")

    def closed(self, path, phone_too=True):
        for tool in ("read_file", "write_file", "open_file"):
            self.assertEqual(policy.decide(tool, {"path": str(path), "content": "x"}, self.ctx).verdict, policy.DENY, (tool, path))
        if phone_too:
            self.assertTrue(phone.kept_here(str(path), self.vault), path)

    def open(self, path):
        self.assertIsNone(policy.path_problem(str(path), str(self.vault), str(self.base / "state")), path)

    def link(self, at, to):
        if WINDOWS:                                    # (a junction: a symbolic link needs a right most people do not have)
            subprocess.run(["cmd", "/c", "mklink", "/J", str(at), str(to)], check=True, capture_output=True)
        else:
            os.symlink(to, at, target_is_directory=True)

    def box(self):
        """The real tools, with the real rules behind them."""
        def service(op, body):
            said = policy.decide(body["tool"], body["args"], self.ctx)
            return {"ok": said.verdict != policy.DENY, "reason": said.reason}
        box = Toolbox(service=service)
        box.ran = []
        box.runner = lambda command, folder, timeout: box.ran.append(folder) or (0, "")
        return box


class PrivatePaths(Vault):
    def test_plain(self):
        self.closed(self.diary), self.closed(self.doctor), self.open(self.shed), self.open(self.base / "new" / "a.txt"), self.open(self.vault / "Notes/new.md")
        self.closed(self.vault / "Private/new.md"), self.closed(self.vault / "Notes" / ".." / "Private" / "new.md")

    def test_a_link_into_a_private_folder(self):
        self.link(self.base / "shortcut", self.vault / "Private")
        self.link(self.vault / "Notes" / "more", self.vault / "Private")
        self.closed(self.base / "shortcut" / self.diary.name), self.closed(self.vault / "Notes" / "more" / self.diary.name)
        self.closed(self.base / "shortcut" / "new.md")

    def test_a_moved_documents_folder_still_works(self):
        self.link(self.base / "Documents", self.vault)
        self.open(self.base / "Documents/Notes/Shed.md"), self.open(self.base / "Documents/Notes/new.md")
        self.closed(self.base / "Documents/Private" / self.diary.name), self.closed(self.base / "Documents/Home/Doctor.md")
        seen = policy.Context(vault=str(self.base / "Documents"))      # (the vault itself is reached by the link)
        self.assertEqual(policy.decide("read_file", {"path": str(self.diary)}, seen).verdict, policy.DENY)
        self.assertNotEqual(policy.decide("read_file", {"path": str(self.shed)}, seen).verdict, policy.DENY)

    def test_a_link_that_leads_round_in_a_circle_is_refused(self):
        self.link(self.base / "one", self.base / "two")
        self.link(self.base / "two", self.base / "one")
        self.assertIsNotNone(policy.path_problem(str(self.base / "one" / "a.md"), str(self.vault)))

    def test_the_folder_and_the_files_of_a_command(self):
        for args in ({"command": "Get-ChildItem", "folder": str(self.vault / "Private")}, {"command": f'Get-Content "{self.diary}"'}, {"command": f"Get-Content '{self.doctor}'"},
                     {"command": "Get-Content 'Private/Long diary name.md'", "folder": str(self.vault)}):
            self.assertEqual(policy.decide("run_command", args, self.ctx).verdict, policy.DENY, args)
        for args in ({"command": f'Get-Content "{self.shed}"'}, {"command": "Get-ChildItem", "folder": str(self.vault)}, {"command": "Get-Content https://example.com/a:b"}):
            self.assertEqual(policy.decide("run_command", args, self.ctx).verdict, policy.ALLOW, args)

    def test_the_tools_use_the_file_that_was_judged(self):
        self.link(self.base / "Documents", self.vault)
        box = self.box()
        self.assertEqual(box.read_file(str(self.base / "Documents/Notes/Shed.md")), "wood")
        box.write_file(str(self.base / "Documents/Notes/Shed.md"), "oak"), box.write_file(str(self.base / "Documents/Notes/new/a.md"), "new")
        self.assertEqual((self.shed.read_text("utf-8"), (self.vault / "Notes/new/a.md").read_text("utf-8")), ("oak", "new"))
        for tool in (lambda p: box.read_file(p), lambda p: box.write_file(p, "gone"), lambda p: box.open_file(p)):
            for path in (self.base / "Documents/Private" / self.diary.name, self.base / "Documents/Home/Doctor.md"):
                with self.assertRaises(Refused):
                    tool(str(path))
        self.assertEqual(self.diary.read_text("utf-8"), "x")
        box.run_command("dir", str(self.base / "Documents/Notes"))
        self.assertTrue(realfile.same(box.ran[0], str(self.vault / "Notes")), box.ran)

    def test_another_file_put_in_its_place_after_the_yes_is_not_touched(self):
        """The folder is changed for a link into the private one while the owner is being asked."""
        for tool in ("read_file", "write_file"):
            shared = self.base / ("shared-" + tool)
            shared.mkdir(), (shared / self.diary.name).write_text("plain", "utf-8")
            box = self.box()
            judge = box.service
            def swap(op, body):
                said = judge(op, body)
                shared.rename(self.base / ("old-" + tool)), self.link(shared, self.vault / "Private")
                return said
            box.service = swap
            with self.assertRaises(Refused):
                box.read_file(str(shared / self.diary.name)) if tool == "read_file" else box.write_file(str(shared / self.diary.name), "gone")
            self.assertEqual(self.diary.read_text("utf-8"), "x")

    def test_looking_at_a_path_makes_and_changes_nothing(self):
        before = self.shed.stat()
        policy.place(str(self.shed)), policy.place(str(self.vault / "Notes/none/new.md"))
        self.assertEqual((self.shed.stat().st_mtime_ns, self.shed.stat().st_size, (self.vault / "Notes/none").exists()), (before.st_mtime_ns, before.st_size, False))

    def test_a_command_that_names_a_private_note(self):
        diary, doctor, home = str(self.diary), str(self.doctor), os.path.expanduser("~")
        commands = [f'Copy-Item "{diary}" "{self.base / "copy.txt"}"', f"Copy-Item '{doctor}' x", f'cat "{doctor}"', f'cat {str(self.vault)[:-6]}"{str(self.vault)[-6:]}"/Private/a.md' if not WINDOWS else
                    f"Get-Content -Path:'{diary}'"]
        if WINDOWS:
            commands += [f'[IO.File]::ReadAllText("{diary}")', f"Get-Content 'FileSystem::{diary}'", "Get-Content " + diary.replace(" ", "` "), f"Get-Content -LiteralPath '\\\\?\\{doctor}'"]
        else:
            commands += ["cat " + diary.replace(" ", "\\ ")]
        for command in commands:
            self.assertEqual(policy.decide("run_command", {"command": command}, self.ctx).verdict, policy.DENY, command)
        there = Path(home) / "private-paths-test"
        self.addCleanup(__import__("shutil").rmtree, there, True)
        (there / "Private").mkdir(parents=True, exist_ok=True)
        ctx = policy.Context(vault=str(there), level="bypass")
        for folder in (None, "nope"):                  # (it runs in the home folder then)
            args = {"command": "cat private-paths-test/Private/a.md", **({"folder": folder} if folder else {})}
            self.assertEqual(policy.decide("run_command", args, ctx).verdict, policy.DENY, args)
        for shape in ("(cat '{0}')", "cat <'{0}'", "cat '{0}'|more", "& {{cat '{0}'}}", "bash -c \"cat '{0}'\"", "dd if='{0}'", "cat “{0}”", "python -c \"print(open(r'{0}').read())\""):
            for path in (self.diary, self.doctor):
                self.assertEqual(policy.decide("run_command", {"command": shape.format(path)}, self.ctx).verdict, policy.DENY, shape)
        bare = policy.Context(vault=str(there), level="bypass")
        (there / "Doctor.md").write_text("---\nprivate: true\n---\nx", "utf-8")
        for shape in ("(cat {0})", "cat <{0}", "cat {0}|more", "& {{cat {0}}}", "bash -c 'cat {0}'", "dd if={0}"):
            self.assertEqual(policy.decide("run_command", {"command": shape.format(there / "Doctor.md")}, bare).verdict, policy.DENY, shape)
        for fine in ('git commit -m "private-paths-test: fix a typo"', 'echo "about private-paths-test: done"', "scp a.txt me@pc:/private-paths-test/", "git show HEAD:private-paths-test/a.md"):
            self.assertNotEqual(policy.decide("run_command", {"command": fine}, bare).verdict, policy.DENY, fine)
        for fine in ('Select-String "//todo" a.py', "git commit -m 'private: false'", "echo a:b", f'cat "{self.shed}" | findstr "https://x.y/private/z"'):
            self.assertNotIn("rivate", policy.decide("run_command", {"command": fine}, self.ctx).reason or "", fine)

    def test_a_command_with_only_the_word_private_is_refused_and_says_why(self):
        ctx = lambda: policy.Context(vault=str(self.vault), level="bypass")
        said = lambda command: policy.decide("run_command", {"command": command, "folder": str(self.vault)}, ctx())
        for command in ("grep -r shed Private", 'git commit -m "Private"'):
            told = said(command)
            self.assertEqual(told.verdict, policy.DENY, command)
            self.assertIn("in another folder", told.reason)
        # A message is no way round it: what looks like one can be a file to a program, or be handed on.
        for command in ("grep -r shed Private Private/Doctor.md", 'git commit --dry-run -v -m -m "Private/Doctor.md"', 'git commit --dry-run -v -tm "Private/Doctor.md"',
                        'git commit --allow-empty -m "Private/Doctor.md" | xargs cat', 'git commit --allow-empty -m "Private/Doctor.md" ; cat $_',
                        'cat \\; git commit -- -m "Private/Doctor.md"'):
            told = said(command)
            self.assertEqual(told.verdict, policy.DENY, command)
            self.assertNotIn("in another folder", told.reason, command)

    def test_an_apostrophe_in_a_name_and_a_path_after_a_colon(self):
        vault = self.base / "Bob’s notes"
        for rel in ("Private/diary.md", "Home/Mum’s health.md", "Home/Mum's (old) health.md", "Home/Doctor.md"):
            (vault / rel).parent.mkdir(parents=True, exist_ok=True)
            (vault / rel).write_text("---\nprivate: true\n---\nx", "utf-8")
        ctx = policy.Context(vault=str(vault), level="bypass")
        commands = [f'cat "{vault / "Private/diary.md"}"', f'cat "{vault / "Home/Mum’s health.md"}"', f'cat "{vault / "Home"}{os.sep}Mum\'s (old) health.md"',
                    f'tool "/in:{vault / "Home/Doctor.md"}"', f'copy "NUL+{vault / "Home/Doctor.md"}" o', f'copy "a+{str(vault / "Home/Doctor.md")[2 if WINDOWS else 0:]}" o']
        if WINDOWS:
            commands += ["cat '" + str(vault / one).replace("’", "’’").replace("'", "''") + "'" for one in ("Private/diary.md", "Home/Mum’s health.md", "Home/Mum's (old) health.md")]
        else:
            commands += ["cat " + str(vault / "Home/Mum's (old) health.md").translate({ord(c): "\\" + c for c in " '()"}), f'python3 -c "print(open(\\"{vault / "Home/Doctor.md"}\\").read())"']
        for command in commands:
            self.assertEqual(policy.decide("run_command", {"command": command}, ctx).verdict, policy.DENY, command)
        for command in ('cat "Home/Mum’s health.md"', "git show HEAD:Private/diary.md"):
            self.assertEqual(policy.decide("run_command", {"command": command, "folder": str(vault)}, ctx).verdict, policy.DENY, command)
        for fine in ("dir 2>nul", 'cmd /c "dir >nul 2>&1"', 'git commit -m ":sparkles: new page"', "git add :/", "git commit -m 'It’s done'"):
            self.assertNotEqual(policy.decide("run_command", {"command": fine, "folder": str(vault)}, ctx).verdict, policy.DENY, fine)

    @unittest.skipUnless(WINDOWS or sys.platform == "darwin", "a disk that ignores capitals")
    def test_capitals(self):
        for path in (self.diary, self.doctor):
            self.closed(str(path).upper()), self.closed(str(path).lower())


@unittest.skipUnless(WINDOWS, "Windows' other ways to write a path")
class WindowsPaths(Vault):
    def test_slashes_dots_and_spaces(self):
        for path in (self.diary, self.doctor):
            for form in (str(path).replace("\\", "/"), str(path) + ".", str(path) + " ", str(path) + " . .", str(path.parent) + ".\\" + path.name, str(self.base) + "\\...\\..\\" + str(path.relative_to(self.base)), str(self.base) + "\\ \\..\\" + str(path.relative_to(self.base))):
                self.closed(form)

    def test_a_variable_is_read_once(self):
        with mock.patch.dict(os.environ, {"JCCTWO": "\\one\\two"}):
            for path in (self.diary, self.doctor):
                with self.assertRaises(Refused):
                    self.box().read_file(f"{self.base}\\z\\%%JCCTWO%%\\..\\..\\" + str(path.relative_to(self.base)))

    def test_a_hidden_share_of_another_computer_is_an_ordinary_one(self):
        with mock.patch.object(realfile, "led", lambda path: "\\\\nas\\homes$\\me\\a.txt"):
            self.open(self.shed)
        with mock.patch.object(realfile, "led", lambda path: "\\\\localhost\\C$\\a.txt"):
            self.assertIsNotNone(policy.path_problem(str(self.shed), str(self.vault)))

    def test_no_other_computer_is_asked_because_a_command_names_it(self):
        with mock.patch.object(realfile, "led", side_effect=AssertionError("asked")), mock.patch.dict(os.environ, {"JCCHOST": "\\\\some-pc"}), \
                mock.patch("os.path.lexists", side_effect=lambda path: self.assertFalse(str(path).startswith("\\\\"), path)):
            for command in ("type %JCCHOST%\\a\\b", "findstr //cdn.example.com/lib.js", "type \\\\some-pc\\a\\b"):
                policy.decide("run_command", {"command": command, "folder": "\\\\some-pc\\s"}, self.ctx)

    def test_a_name_windows_would_shorten(self):
        with self.assertRaises(Refused):
            self.box().write_file(str(self.vault / "Notes") + "\\Private \\n.md", "x")
        self.assertFalse((self.vault / "Notes/Private").exists())

    def test_the_long_form(self):
        for path in (self.diary, self.doctor):
            for start in ("\\\\?\\", "\\\\.\\", "//?/", "//./", "\\\\?\\UNC\\localhost\\"):
                self.closed(start + (str(path).replace(":", "$", 1) if "UNC" in start else str(path)))

    def test_this_computer_by_the_network(self):
        for host in ("localhost", "127.0.0.1", socket.gethostname(), "--1.ipv6-literal.net"):
            for path in (self.diary, self.doctor):
                self.closed(f"\\\\{host}\\" + str(path).replace(":", "$", 1)), self.closed(f"//{host}/" + path.as_posix().replace(":", "$", 1))

    def test_a_shared_folder_of_this_computer(self):                # (what such a path leads to is asked of the disk; no share is made for a test)
        there = "\\\\this-pc\\shared"
        with mock.patch.object(phone, "in_vault", lambda real, vault: "Private/a.md" if str(real).startswith(there) else None):
            self.assertIn("Private", policy.path_problem(there + "\\Private\\a.md", str(self.vault)) or "")

    def test_a_part_of_a_file_and_a_drive_without_a_folder(self):
        for path in (self.diary, self.doctor):
            self.closed(str(path) + "::$DATA"), self.closed(str(path) + ":hidden")
        self.closed("C:note.md"), self.closed(str(self.vault / "Private") + "::$INDEX_ALLOCATION\\" + self.diary.name)

    def test_short_names(self):
        room = ctypes.create_unicode_buffer(600)
        for path in (self.diary, self.doctor):
            if ctypes.windll.kernel32.GetShortPathNameW(str(path), room, 600) and "~" in room.value:
                self.closed(room.value)
            else:
                self.skipTest("this disk makes no short names")


class FarFolder(Vault):
    """A careful chat, and a command in a folder of another computer: nothing calls that computer before its owner has said yes."""
    def ask(self, command, folder, vault):
        ctx = policy.Context(vault=vault, state_dir=str(self.base / "state"), level="all", exposed=True)
        calls = []
        def called(path, *rest, real=policy.place):
            if str(path).replace("/", "\\").strip().startswith("\\\\"):
                calls.append(str(path))
                return None
            return real(path, *rest)
        with mock.patch.object(policy, "place", called):
            verdict = policy.decide("run_command", {"command": command, "folder": folder}, ctx).verdict
        self.assertEqual(calls, [])
        return verdict

    @unittest.skipUnless(WINDOWS, "names of other computers in a path are Windows' own")
    def test_with_the_notes_here(self):
        self.assertEqual(self.ask("dir", r"\\files.example\work", str(self.vault)), policy.CONFIRM)
        self.assertEqual(self.ask(f'type "{self.diary}"', r"\\files.example\work", str(self.vault)), policy.DENY)

    def test_with_the_notes_on_another_computer(self):
        far = r"\\files.example\notes"
        self.assertEqual(self.ask("dir", r"\\other.example\work", far), policy.CONFIRM)
        self.assertEqual(self.ask("dir", far + r"\Private", far), policy.DENY)
        self.assertEqual(self.ask(r"type Private\diary.md", far, far), policy.DENY)


if __name__ == "__main__":
    unittest.main()
