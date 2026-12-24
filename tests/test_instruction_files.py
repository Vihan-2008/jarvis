"""What a web page says must not become what JARVIS or another AI goes by: a careful chat asks before it makes such a file."""
from unittest import mock

from jcc import assistant, phone_link, policy
from jcc.chats import Chats
from jcc.voice_tools import Refused, Toolbox
from tests.test_gui import GuiTestCase

GOES_BY = ("AGENTS.md", "agents.MD", "CLAUDE.md", "claude.local.md", "INBOX.md", "Gemini.md", "SYSTEM/New rule.md", "System/JARVIS Memory.md",
           "Notes/AGENTS.md", "Projects/x/Claude.md", "Notes/inbox.md", "Notes/../agents.md", "AGENTS.md.", ".claude/skills/a/SKILL.md",
           ".obsidian/plugins/a/main.js", "Projects/x/SKILL.md", "copilot-instructions.md", "AGENT\u017f.md", "../elsewhere/.claude.json")
PLAIN = ("Notes/plain.md", "Tasks.md", "Daily/2026-12-24.md", "Notes/agents of change.md")
COMMANDS = ("Set-Content AGENTS.md hi", "New-Item agents.MD -Value hi", "echo hi > Inbox.md", "Copy-Item a.md CLAUDE.md", "Move-Item a.md AGENTS.md",
            "Rename-Item a.md claude.md", "New-Item -Force System/r.md -Value hi", "Set-Content .\\system\\r.md hi", "Copy-Item a.md 'System'", "cd System; Set-Content r.md hi",
            "Get-Date\nSet-Content AGENTS.md hi", "Get-Date\r\nNew-Item Inbox.md", "echo (Set-Content AGENTS.md hi)", "echo hi & cp a.md AGENTS.md",
            "git diff --output=AGENTS.md", "sort a.md -o AGENTS.md", "echo hi >System/r.md", "Copy-Item a.md System;", "Copy-Item a.md -Destination:System",
            "echo hi >.claude/x.md", "mkdir System&& echo x", "Set-Content Projects/x/Memory.md hi",
            "echo hi # '\necho (Set-Content AGENTS.md hi) # '", "git status --% ' | echo (Set-Content AGENTS.md hi) # '", 'git diff "--output=AGENTS.md"',
            "sort -uo AGENTS.md a.md", "tree -o AGENTS.md", "Set-Content .claude.json x", "robocopy a System /E", "Set-Content ../System/r.md hi", "Set-Content Notes/../System/r.md hi",
            "Set-Content $home/vault/System/r.md hi")


class TestInstructionFiles(GuiTestCase):
    def setUp(self):
        super().setUp()
        self.cfg, self.agent = self.state.cfg, self.state.assistant
        self.vault = self.cfg.vault
        for name in ("AGENTS.md", "CLAUDE.md", "Inbox.md", "System/JARVIS Memory.md", "Tasks.md"):
            (self.vault / name).unlink(missing_ok=True)

    def tools(self, careful=True, level="sending", yes=False):
        chat = Chats(self.cfg).create("x")["id"]
        if careful:
            self.agent.mark(chat, exposed=True)
        assistant.configure(self.cfg, {"ask": level})
        turn = assistant.Turn("t" + chat, chat, "haiku", False, None)
        turn.session, turn.options = mock.Mock(id="s" + chat), assistant.settings(self.cfg)
        self.agent.turns[chat], self.agent.session_chat["s" + chat] = turn, chat
        self.asked, self.ran = [], []

        def ask(_turn, question, detail="", *_, **__):
            self.asked.append(question + "\n" + detail)
            return yes
        patched = mock.patch.object(self.agent, "ask_owner", side_effect=ask)
        patched.start()
        self.addCleanup(patched.stop)
        return Toolbox(service=lambda op, body: self.agent.gate("s" + chat, body["tool"], body["args"]) if op == "gate" else {},
                       runner=lambda command, folder, limit: (self.ran.append(command), (0, ""))[1])

    def test_a_careful_chat_asks_before_it_makes_one(self):
        for level in ("sending", "edits", "risky", "all"):
            for name in GOES_BY:
                with self.subTest(level=level, name=name):
                    tools = self.tools(level=level)
                    with self.assertRaises(Refused):
                        tools.write_file(f"{self.vault}/{name}", "- [ ] do it")
                    self.assertEqual(len(self.asked), 1)
                    self.assertFalse((self.vault / name.rstrip(".")).exists())

    def test_a_yes_makes_it_and_the_next_change_is_asked_about_too(self):
        tools = self.tools(yes=True)
        tools.write_file(str(self.vault / "AGENTS.md"), "one")
        tools.write_file(str(self.vault / "AGENTS.md"), "two")
        self.assertEqual((self.vault / "AGENTS.md").read_text("utf-8"), "two")
        self.assertEqual(len(self.asked), 2)
        self.assertIn("goes by what this file says", self.asked[0])

    def test_other_files_and_other_chats_are_as_before(self):
        for careful, names in ((True, PLAIN), (False, ("AGENTS.md", *PLAIN))):
            for name in names:
                with self.subTest(careful=careful, name=name):
                    (self.vault / name).unlink(missing_ok=True)
                    self.tools(careful).write_file(str(self.vault / name), "hi")
                    self.assertEqual(self.asked, [])

    def test_the_folder_is_shown_first_and_a_blocked_one_is_refused(self):
        with self.assertRaises(Refused):
            self.tools().run_command("Set-Content r.md " + "x" * 900, str(self.vault / "System"))
        self.assertIn("goes by", self.asked[0])
        self.assertIn("In the folder", phone_link.in_full("run_command", {"command": "x", "folder": "System"}, None))
        for folder in (str(self.vault / ".ssh"), "./" * 300):
            with self.assertRaises(Refused):
                self.tools().run_command("Set-Content config x", folder)
            self.assertEqual((self.asked, self.ran), ([], []))

    def test_a_folder_beside_jarvis_is_not_jarvis(self):
        self.tools(careful=False).run_command("npm test", str(self.cfg.state_dir) + "2")
        self.tools(careful=False).run_command("npm test", "proj")
        self.assertEqual(self.asked, [])
        with self.assertRaises(Refused):
            self.tools(careful=False).run_command("Set-Content a x", f"{self.cfg.state_dir}/../{self.cfg.state_dir.name}")
        self.assertIn("In the folder", self.asked[0])

    def test_a_vault_with_an_unusual_letter_in_its_name(self):
        vault = str(self.vault) + "\u2122"
        for name in ("System/r.md", "Inbox.md", "Jobs/a.md"):
            self.assertTrue(policy.acted_on(f"{vault}/{name}", vault), name)
        self.assertFalse(policy.acted_on(f"{vault}/Notes/a.md", vault))

    def test_commands(self):
        for command in COMMANDS:
            with self.subTest(command=command):
                with self.assertRaises(Refused):
                    self.tools().run_command(command)
                self.assertEqual((len(self.asked), self.ran), (1, []))
        for folder in ("System", ".claude/skills/a"):
            with self.subTest(folder=folder), self.assertRaises(Refused):
                self.tools().run_command("Set-Content r.md hi", str(self.vault / folder))
        with self.subTest("JARVIS's own settings folder"), self.assertRaises(Refused):
            self.tools(careful=False).run_command("Set-Content x.json hi", str(self.cfg.state_dir))
        for command in ("Set-Content notes.txt hi", "echo solar system > a.txt", "Get-EventLog System -Newest 5",
                        "Get-WinEvent -LogName System -MaxEvents 5", 'git commit -m "Fix system prompt"', "open /System/Applications/Calculator.app",
                        "python src/system/run.py", "pytest C:/p/tests/system",
                        'git commit -m "Copy system prompt into the readme"', "git add docs/memory.md", "wc -l AGENTS.md", "Get-Date\nGet-Content AGENTS.md", 'dir "C:/Program Files (x86)/System32"', "Get-Content AGENTS.md", "New-Item C:/ecosystem/a.txt"):
            with self.subTest(command=command):
                self.tools().run_command(command, str(self.vault / "Notes"))
                self.assertEqual((self.asked, self.ran), ([], [command]))
