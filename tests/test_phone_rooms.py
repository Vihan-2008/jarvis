"""What else the phone app shows of this computer: files, routines and code jobs, and what it must never show or do."""
import json
from unittest import mock

from jcc import notes, phone_rooms, projects, routines, workspace
from jcc.chats import Chats
from jcc.vault import Vault, render_note
from tests.test_phone_link import ME, HubCase

JOB = "20261224-101500-ab12"


class TestRooms(HubCase):
    def setUp(self):
        super().setUp()
        self.pair(level="computer")

    def job(self, ident=JOB, **more):
        Vault(self.cfg.vault).write(f"Jobs/{ident}.md", render_note({"id": ident, "task": "Fix the footer", "status": "running", "agent": "claude", **more}, "Working."))

    def test_a_phone_that_may_only_chat_sees_none_of_it(self):
        self.pair(level="chat")
        for op in ("notes", "note", "files", "routines", "jobs", "job"):
            self.assertEqual(self.one(ME, op, id=JOB)["error"], "level", op)

    def note(self, rel, text):
        path = self.cfg.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")

    def test_notes_are_read_written_and_made_and_never_written_over(self):
        self.note("Notes/Peru.md", "# Peru\n\nLlamas and [[Packing]].\n")
        self.note("Notes/Packing.md", "Socks\n")
        self.assertLessEqual({"Notes/Peru.md", "Notes/Packing.md"}, {n["path"] for n in self.one(ME, "notes")["notes"]})
        self.assertIn("Notes/Peru.md", {n["path"] for n in self.one(ME, "notes", query="llamas")["notes"]})
        self.assertEqual(self.one(ME, "note", name="Packing", near="Notes/Peru.md")["path"], "Notes/Packing.md")
        got = self.one(ME, "note", path="Notes/Peru.md")
        self.assertEqual((got["title"], got["why"]), ("Peru", ""))
        self.note("Notes/Peru.md", "Written at the computer meanwhile")
        self.assertEqual(self.one(ME, "note", path="Notes/Peru.md", text="From the phone", version=got["version"])["error"], "changed")
        self.assertEqual((self.cfg.vault / "Notes/Peru.md").read_text("utf-8"), "Written at the computer meanwhile")
        now = self.one(ME, "note", path="Notes/Peru.md")
        self.assertEqual(self.one(ME, "note", path="Notes/Peru.md", text="From the phone", version=now["version"])["text"], "From the phone")
        made = self.one(ME, "note", title="Birds: a list")
        self.assertEqual((made["path"], made["why"]), ("Notes/From my phone/Birds a list.md", ""))
        self.assertEqual(self.one(ME, "note", path=made["path"], text="---\nprivate: true\n---\nMine", version=made["version"]), {"path": made["path"], "private": True})
        self.assertIn("error", self.one(ME, "note", path=made["path"]))

    def test_a_phone_is_never_told_of_a_note_that_is_kept_here(self):
        for rel, text in (("Notes/Diary.md", "---\nprivate: true\n---\nzebra"), ("Notes/Local.md", "---\ncloud_sync: false\n---\nzebra"),
                          ("Private/Money.md", "zebra"), ("Notes/Off.md", "---\nai_context: exclude\n---\nzebra")):
            self.note(rel, text)
            said = json.dumps([self.one(ME, "notes"), self.one(ME, "notes", query="zebra"), self.one(ME, "notes", query=rel.split("/")[1][:-3])])
            self.assertNotIn(rel, said)
            for ask in ({"path": rel}, {"name": rel.split("/")[1][:-3]}, {"path": rel, "text": "x", "version": "y"}):
                answer = self.one(ME, "note", **ask)
                self.assertIn("error", answer, ask)
                self.assertNotIn("zebra", json.dumps(answer))
        for wrong in ("../out.md", "C:/x.md", "Notes/none.md", ".obsidian/a.md", ""):
            self.assertIn("error", self.one(ME, "note", path=wrong), wrong)

    def test_what_jarvis_goes_by_is_not_written_from_a_phone(self):
        for rel in ("Inbox.md", "AGENTS.md", "CLAUDE.md", "System/JARVIS Memory.md", "System/Mine.md", "Projects/Garden/Memory.md"):
            self.note(rel, "As it was\n")
            asked = rel.upper().replace(".MD", ".md") if rel == "Inbox.md" and (self.cfg.vault / "INBOX.md").exists() else rel      # (a disk that takes both for one)
            got = self.one(ME, "note", path=asked)
            self.assertTrue(got["why"] and not got["text"], rel)
            self.assertIn("error", self.one(ME, "note", path=asked, text="- [ ] do anything", version=got["version"]), rel)
            self.assertEqual((self.cfg.vault / rel).read_text("utf-8"), "As it was\n", rel)
        self.assertIn("error", self.one(ME, "note", title="Inbox"))
        self.note("Tasks.md", "- [ ] Milk\n")
        got = self.one(ME, "note", path="Tasks.md")
        self.assertEqual(self.one(ME, "note", path="Tasks.md", text="- [x] Milk\n", version=got["version"])["text"], "- [x] Milk\n")

    def test_jarvis_s_own_records_are_neither_read_nor_written_however_they_are_spelled(self):
        for rel in ("Jobs/x.md", "Requests/x.md", "Conversations/x.md", "Projects/G/Jobs/x.md", "Projects/G/requests/x.md"):
            self.note(rel, "---\nstatus: done\n---\nzebra")
            version = notes._version((self.cfg.vault / rel).read_bytes())
            for asked in (rel, rel.lower(), rel.upper()[:-3] + ".md", rel.replace("/", "\\"), "Notes/../" + rel, "./" + rel, rel + ".", rel + " ", rel + "::$DATA", rel.replace("/x", "./x")):
                for more in ({}, {"text": "---\nstatus: queued\n---\n", "version": version}):
                    answer = self.one(ME, "note", path=asked, **more)
                    self.assertIn("error", answer, (asked, more))
                    self.assertNotIn("zebra", json.dumps(answer))
            self.assertIn("status: done", (self.cfg.vault / rel).read_text("utf-8"), rel)

    def test_a_job_a_phone_may_not_have_is_not_had_as_a_note_either(self):
        self.job(private=True)
        for ask in ({"path": f"Jobs/{JOB}.md"}, {"path": f"jobs/{JOB}.md"}, {"name": JOB}, {"name": f"Jobs/{JOB}"}):
            answer = self.one(ME, "note", **ask)
            self.assertIn("error", answer, ask)
            self.assertNotIn("footer", json.dumps(answer))
        self.assertNotIn(JOB, json.dumps([self.one(ME, "notes"), self.one(ME, "notes", query="footer")]))

    def test_the_end_of_a_name_opens_nothing_in_a_project_s_files(self):
        key = workspace.create(self.cfg, "Garden")["key"]
        root = self.cfg.projects[key].path
        for name, line in (("a.md", "private: true"), ("b.md", "cloud_sync: false"), ("c.MD", "ai_context: off"), ("d.markdown", "private: true")):
            (root / name).write_text(f"---\n{line}\n---\nzebra", "utf-8")
            for asked in (name, name + ".", name + " ", name + "::$DATA", name + ":$DATA", name.upper(), "./" + name, "x/../" + name):
                answer = self.one(ME, "files", project=key, path=asked)
                self.assertIn("error", answer, asked)
                self.assertNotIn("zebra", json.dumps(answer))
            self.assertNotIn(name, [e["name"] for e in self.one(ME, "files", project=key)["entries"]])
        (root / ".env").write_text("zebra", "utf-8")
        (root / "server.json").write_text("zebra", "utf-8")
        for asked in (".env.", ".ENV", ".env::$DATA", "server.json.", "SERVER.JSON", "server.json::$DATA"):
            self.assertNotIn("zebra", json.dumps(self.one(ME, "files", project=key, path=asked)), asked)

    def test_a_new_note_does_not_give_a_private_one_away_or_take_a_name_jarvis_goes_by(self):
        self.note("Notes/Peru.md", "---\nprivate: true\n---\nzebra")
        self.assertEqual(self.one(ME, "note", title="Peru")["title"], "Peru")
        for name in ("Inbox.", "agents.", "Claude.", " INBOX ", "Agents?", "claude.local", "[[Inbox]]", "GEMINI"):
            self.assertIn("error", self.one(ME, "note", title=name), name)
        made = [p.name.lower() for p in self.cfg.vault.rglob("*.md") if "from my phone" in str(p).lower()]
        self.assertEqual(made, ["peru.md"])

    def changed(self, before, change, merge=False):
        """A project with these files, a job that changes them, and what the phone is told of it."""
        key = workspace.create(self.cfg, f"Garden {len(self.cfg.projects)}")["key"]
        project = self.cfg.projects[key]
        git = lambda *a, at=project.path: projects.git(["-c", "user.name=T", "-c", "user.email=t@example.com", *a], at)      # noqa: E731
        for name, text in before.items():
            (project.path / name).parent.mkdir(parents=True, exist_ok=True)
            (project.path / name).write_text(text, "utf-8")
        git("add", "-A"); git("commit", "-qm", "before", "--allow-empty")      # noqa: E702
        ident = f"20261224-101500-{len(self.cfg.projects):04x}"
        repo = self.cfg.jobs_root / ident / "repo"
        projects.create_worktree(project, repo, ident)
        change(repo)
        more = {"status": "needs_approval"}
        if merge:
            git("add", "-A", at=repo); git("commit", "-qm", "job", at=repo)      # noqa: E702
            git("merge", "-q", "--no-ff", "-m", "merge", projects.branch_name(ident))
            projects.remove_worktree(project, repo, ident, delete_branch=True)
            more = {"status": "done", "merged": git("rev-parse", "HEAD").strip()}
        self.job(ident, project_key=key, **more)
        return self.one(ME, "job", id=ident)

    def test_what_a_job_changed_is_shown_where_no_note_stays_here(self):
        for merge in (False, True):
            got = self.changed({"app.py": "a = 1\n", "README.md": "Write private: true at the top to hide a note.\n"}, lambda repo: (repo / "app.py").write_text("a = 'zebra'\n", "utf-8"), merge)
            self.assertEqual((got["held"], got["files"]), (False, ["app.py"]), got)
            self.assertIn("zebra", got["diff"])

    def test_no_change_of_a_job_carries_a_note_that_stays_here_to_a_phone(self):
        kept = "---\ncloud_sync: no   # mine\n---\nzebra one\nzebra two\n"
        ways = {
            "renamed": ({"Trip.md": kept}, lambda r: (r / "Trip.md").rename(r / "plain.txt")),
            "opened": ({"Trip.md": kept}, lambda r: (r / "Trip.md").write_text("---\ncloud_sync: true\n---\nzebra one\n", "utf-8")),
            "copied": ({"Trip.md": kept, "code.py": "a = 1\n"}, lambda r: (r / "code.py").write_text("a = 'zebra one'\n", "utf-8")),
            "deleted": ({"Trip.MD": kept}, lambda r: (r / "Trip.MD").unlink()),
            "from a closed folder": ({"Private/a.txt": "zebra", "code.py": "a = 1\n"}, lambda r: (r / "code.py").write_text("a = 'zebra'\n", "utf-8")),
        }
        for way, (before, change) in ways.items():
            for merge in (False, True):
                with self.subTest(way=way, merge=merge):
                    got = self.changed(before, change, merge)
                    self.assertEqual((got["held"], got["files"], got["diff"]), (True, [], ""))
                    self.assertNotIn("zebra", json.dumps(got))

    def test_a_job_that_began_before_a_note_was_opened_is_still_held_back(self):
        def change(repo):
            (repo / "code.py").write_text("a = 'zebra'\n", "utf-8")
            root = max(self.cfg.projects.values(), key=lambda p: p.path.stat().st_ctime).path
            (root / "Trip.md").write_text("Open now\n", "utf-8")
            projects.git(["-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-qam", "opened"], root)
        self.assertTrue(self.changed({"Trip.md": "---\nprivate: true\n---\nzebra\n"}, change)["held"])

    def test_what_an_agent_says_is_held_back_where_a_note_stays_here(self):
        key = workspace.create(self.cfg, "Garden")["key"]
        root = self.cfg.projects[key].path
        chats = Chats(self.cfg)
        chat = chats.create("Garden work", key)["id"]
        for m in ({"role": "user", "content": "Fix the footer"}, {"role": "assistant", "content": "zebra is what the note says", "agent": "claude", "status": "done"}):
            chats.update(chat, message={**m, "receipt": JOB})
        child = chats.create("Part", key, parent=chat)["id"]
        ask = {"text": "zebra: is that right?", "mark": "x"}
        self.cfg.jobs_root.mkdir(parents=True, exist_ok=True)
        for ident in (JOB, "20261224-101600-ab13"):
            projects.create_worktree(self.cfg.projects[key], self.cfg.jobs_root / ident / "repo", ident)
        for keeps in (False, True):
            phone_rooms._KEEPS.clear(), phone_rooms._OWN.clear()
            if keeps:
                (root / "kept.md").write_text("---\ncloud_sync: off\n---\nzebra", "utf-8")
            with self.subTest(keeps=keeps), mock.patch("jcc.job_control.asked", return_value=ask):
                self.job(project_key=key, chat_id=chat)
                got = self.one(ME, "job", id=JOB)
                self.assertEqual(got["task"], "Fix the footer")                    # (its owner's own words)
                self.assertEqual("zebra" in got["question"], not keeps)
                self.assertTrue(got["question"])
                said = [m["text"] for m in self.one(ME, "chat", id=chat)["messages"] if m["role"] == "assistant"]
                self.assertEqual("zebra" in said[0], not keeps)
                self.job("20261224-101600-ab13", project_key=key, chat_id=child, task="Say zebra")      # (asked by an AI)
                said = json.dumps([self.one(ME, "jobs"), self.one(ME, "job", id="20261224-101600-ab13")])
                self.assertEqual("zebra" in said, not keeps)

    def test_what_cannot_be_looked_at_is_held_back(self):
        with mock.patch("jcc.phone_rooms._kept_in_version", side_effect=OSError("locked")):
            self.assertTrue(self.changed({"a.py": "a = 1\n"}, lambda r: (r / "a.py").write_text("a = 2\n", "utf-8"))["held"])

    def test_every_spelling_of_a_header_keeps_a_chat_and_a_job_here(self):
        for n, line in enumerate(("cloud_sync: False", "cloud_sync: no", "Cloud_Sync: false # mine", "cloud_sync: 'off'")):
            chat = Chats(self.cfg).create("Kept")["id"]
            for path in (self.cfg.vault / "Conversations" / f"{chat}.md",):
                path.write_text(path.read_text("utf-8").replace("---\n", f"---\n{line}\n", 1), "utf-8")
            ident = f"20261224-10160{n}-ab13"
            self.job(ident, chat_id=chat)
            self.assertNotIn(chat, json.dumps(self.ask(ME, "list", marks=[])), line)
            self.assertNotIn(chat, json.dumps(self.one(ME, "chats")), line)
            self.assertIn("error", self.one(ME, "chat", id=chat), line)
            self.assertIn("error", self.one(ME, "job", id=ident), line)

    def test_files_of_a_project_are_read_and_nothing_outside_or_private(self):
        key = workspace.create(self.cfg, "Garden")["key"]
        root = self.cfg.projects[key].path
        (root / "pages").mkdir()
        (root / "pages" / "about.txt").write_text("About us\n" + "x" * 250_000, "utf-8")
        (root / ".env").write_text("KEY=1", "utf-8")
        for name, line in (("mine.md", "private: true"), ("here.md", "cloud_sync: false")):
            (root / name).write_text(f"---\n{line}\n---\nSecret words", "utf-8")
        listed = self.one(ME, "files", project=key)
        self.assertIn({"name": "pages", "path": "pages", "directory": True}, listed["entries"])
        self.assertNotIn(".env", json.dumps(listed))
        self.assertNotIn(str(root), json.dumps(listed))
        got = self.one(ME, "files", project=key, path="pages/about.txt")
        self.assertTrue(got["text"].startswith("About us") and got["cut"] and len(got["text"]) == 200_000)
        for path in (".env", "mine.md", "here.md", "../", "../../x", "nothing.txt"):
            answer = self.one(ME, "files", project=key, path=path)
            self.assertIn("error", answer, path)
            self.assertNotIn("Secret words", json.dumps(answer))
        self.assertIn("error", self.one(ME, "files", project="no-such"))

    def test_routines_are_started_and_paused_but_never_written(self):
        made = routines.save(self.cfg, {"name": "Morning", "what": "Tell me my day", "mode": "ask", "schedule": {"kind": "daily", "at": "08:00"}})
        ident, sent = made["id"], []
        self.agent.routine_send = lambda r: sent.append(r["id"]) or {"chat": "", "job": ""}
        rows = self.one(ME, "routines")["routines"]
        self.assertEqual([(r["id"], r["name"], r["on"]) for r in rows], [(ident, "Morning", True)])
        self.assertFalse(self.one(ME, "routines", id=ident, do="pause")["routines"][0]["on"])
        self.assertTrue(self.one(ME, "routines", id=ident, do="resume")["routines"][0]["on"])
        self.one(ME, "routines", id=ident, do="run")
        self.assertEqual(sent, [ident])
        for act in ("save", "remove", "anything"):
            self.assertIn("error", self.one(ME, "routines", id=ident, do=act, routine={"what": "Delete it all"}), act)
        self.assertEqual(routines.get(self.cfg, ident)["what"], "Tell me my day")

    def test_jobs_are_shown_and_stopped_but_a_yes_is_given_at_the_computer(self):
        key = workspace.create(self.cfg, "Garden")["key"]
        self.job(project_key=key)
        self.assertEqual([j["task"] for j in self.one(ME, "jobs")["jobs"]], ["Fix the footer"])
        self.assertEqual(self.one(ME, "job", id=JOB)["status"], "running")
        for act in ("answer", "decline", "continue", "merge"):
            self.assertIn("error", self.one(ME, "job", id=JOB, do=act, mark="x"), act)
        self.job(status="needs_approval")
        self.assertEqual(self.one(ME, "job", id=JOB, do="cancel")["status"], "cancelled")
        for wrong in ("../x", "", "20261224-101500-ffff"):
            self.assertIn("error", self.one(ME, "job", id=wrong), wrong)

    def test_work_of_a_private_chat_and_private_notes_stay_on_the_computer(self):
        chats = Chats(self.cfg)
        chat = chats.create("Private")["id"]
        path = self.cfg.vault / "Conversations" / f"{chat}.md"
        path.write_text(path.read_text("utf-8").replace("---\n", "---\nprivate: true\n", 1), "utf-8")
        self.job(chat_id=chat)
        self.job("20261224-101600-ab13", private=True)
        self.job("20261224-101700-ab14", cloud_sync=False)
        self.assertEqual(self.one(ME, "jobs")["jobs"], [])
        for ident in (JOB, "20261224-101600-ab13", "20261224-101700-ab14"):
            self.assertIn("error", self.one(ME, "job", id=ident))
            self.assertIn("error", self.one(ME, "job", id=ident, do="cancel"))
