"""JARVIS's own notes screen (jcc/notes.py) and what the window asks of it: listing, search, reading, saving, renaming."""
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from jcc import memory_search, mods, notes, setup_vault, vaults, workspace
from jcc.gui import GuiState


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(lambda: [t.join(30) for t in threading.enumerate() if t.name == 'notes-index'])     # (it has the index open)
        base = Path(folder.name)
        self.vault = base / "state-notes"
        self.vault.mkdir()
        self.cfg = SimpleNamespace(vault=self.vault, state_dir=base / "state", projects={}, protected=[])
        self.cfg.state_dir.mkdir()
        keep = mock.patch.dict(os.environ, {"JCC_OBSIDIAN_HOME": str(base / "obsidian"), "JCC_VAULT": ""})
        keep.start()
        self.addCleanup(keep.stop)

    def put(self, rel, text, raw=None):
        path = self.vault / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw if raw is not None else text.encode())
        return path

    def text(self, rel):
        return (self.vault / rel).read_bytes().decode()


class Reading(Case):
    def test_the_list_has_the_owners_notes_and_not_jarvis_records(self):
        self.put("Ideas/Garden.md", "tomatoes")
        for rel in ("Conversations/20260101-x.md", "Requests/2026/01/a.md", "Jobs/j.md", "Projects/p/Jobs/k.md", "System/Usage.md", "Reports/_About Reports.md"):
            self.put(rel, "record")
        got = notes.listing(self.cfg)
        self.assertEqual([n["path"] for n in got["notes"]], ["Ideas/Garden.md"])
        self.assertEqual([n["path"] for n in notes.listing(self.cfg, folder="System")["notes"]], ["System/Usage.md"])

    def test_search_finds_titles_text_and_chats_but_never_the_text_of_a_private_note(self):
        self.put("Ideas/Garden.md", "sow the tomatoes")
        self.put("Private/Diary.md", "tomatoes and secrets")
        self.put("Home/Doctor.md", "---\nprivate: true\n---\ntomatoes")
        self.put("Conversations/20260101-abc.md", '---\ntitle: "About salad"\n---\ntomatoes in a salad')
        got = notes.listing(self.cfg, "tomatoes")["notes"]
        self.assertEqual({n["path"] for n in got}, {"Ideas/Garden.md", "Conversations/20260101-abc.md"})
        chat = next(n for n in got if n.get("chat"))
        self.assertEqual((chat["chat"], chat["title"]), ("20260101-abc", "About salad"))
        self.assertEqual([n["path"] for n in notes.listing(self.cfg, "diary")["notes"]], ["Private/Diary.md"])       # its owner finds it by its name

    def test_with_a_great_many_new_notes_a_search_does_not_wait_for_all_of_them(self):
        for n in range(12):
            os.utime(self.put(f"Ideas/{n}.md", "walrus"), (1000 + n, 1000 + n))
        with mock.patch.object(memory_search, "AT_ONCE", 5), mock.patch.object(memory_search.threading, "Thread") as later:
            got = memory_search.passages(self.cfg, "walrus", None, 20)
            self.assertEqual({rel for rel, _ in got}, {f"Ideas/{n}.md" for n in range(7, 12)})          # the latest ones first
            later.assert_called_once()
            memory_search.refresh(self.cfg)
            self.assertEqual(len(memory_search.passages(self.cfg, "walrus", None, 20)), 12)
            later.assert_called_once()

    def test_a_first_search_waits_while_another_program_makes_the_index(self):
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        other = sqlite3.connect(self.cfg.state_dir / memory_search.FILE, check_same_thread=False, isolation_level=None)
        self.addCleanup(other.close)
        other.execute("begin immediate")
        done = threading.Timer(0.4, other.execute, ("commit",))
        done.start()
        self.addCleanup(done.join)
        memory_search.refresh(self.cfg)

    def test_notes_searched_from_several_places_at_once_are_each_read_once(self):
        import sqlite3
        for n in range(60):
            self.put(f"Ideas/{n}.md", "walrus")
        with mock.patch.object(memory_search, "AT_ONCE", 7):
            jobs = [threading.Thread(target=memory_search.refresh if n % 2 else lambda cfg: memory_search.passages(cfg, "walrus"), args=(self.cfg,)) for n in range(6)]
            for job in jobs:
                job.start()
            for job in jobs:
                job.join(60)
            memory_search.refresh(self.cfg)
        db = sqlite3.connect(self.cfg.state_dir / memory_search.FILE)
        self.addCleanup(db.close)
        self.assertEqual([db.execute(f"select count(*) from {t}").fetchone()[0] for t in ("files", "passages")], [60, 60])

    def test_a_search_works_while_something_else_is_filling_the_index(self):
        import sqlite3
        self.put("A.md", "walrus")
        memory_search.refresh(self.cfg)
        self.put("B.md", "walrus")
        other = sqlite3.connect(self.cfg.state_dir / memory_search.FILE)
        self.addCleanup(other.close)
        other.execute("begin immediate")                                    # a helper program of JARVIS's
        self.assertEqual([rel for rel, _ in memory_search.passages(self.cfg, "walrus")], ["A.md"])
        other.rollback()
        with memory_search._READING:                                        # JARVIS itself, in the background
            self.assertEqual([rel for rel, _ in memory_search.passages(self.cfg, "walrus")], ["A.md"])
        self.assertEqual({rel for rel, _ in memory_search.passages(self.cfg, "walrus")}, {"A.md", "B.md"})

    def test_nothing_outside_the_vault_or_hidden_is_opened(self):
        outside = self.vault.parent / "outside.md"
        outside.write_text("no", "utf-8")
        self.put(".jarvis/x.md", "no")
        for rel in ("../outside.md", "..\\outside.md", str(outside), ".jarvis/x.md", "a//b.md", "Ideas/x.txt", "", "C:/x.md", "x.md:y.md"):
            with self.subTest(rel), self.assertRaises(ValueError):
                notes.read(self.cfg, rel)

    @unittest.skipIf(sys.platform == "win32", "links need a right on Windows")
    def test_a_link_to_elsewhere_is_not_followed(self):
        outside = self.vault.parent / "outside.md"
        outside.write_text("no", "utf-8")
        (self.vault / "Link.md").symlink_to(outside)
        with self.assertRaises(ValueError):
            notes.read(self.cfg, "Link.md")

    def test_a_link_finds_its_note_by_path_by_name_and_nearest_first(self):
        self.put("A/Plan.md", "a")
        self.put("B/Plan.md", "b")
        self.put("Deep/er/Only.md", "c")
        for said, near, found in (("B/Plan", "", "B/Plan.md"), ("plan", "B/Other.md", "B/Plan.md"), ("Only#Part|shown", "", "Deep/er/Only.md"), ("None", "", "")):
            self.assertEqual(notes.resolve(self.cfg, said, near), found)
        with self.assertRaisesRegex(ValueError, "no note called"):
            notes.read(self.cfg, name="None")

    def test_a_key_in_a_note_is_blanked_out_and_the_note_is_not_edited_here(self):
        path = self.put("Keys.md", "api_key: abcdef123456\nrest")
        got = notes.read(self.cfg, "Keys.md")
        self.assertNotIn("abcdef123456", str(got))
        self.assertTrue(got["why"])
        with self.assertRaises(ValueError):
            notes.save(self.cfg, "Keys.md", "new", got["version"])
        self.assertIn("abcdef123456", path.read_text())

    def test_records_are_read_only_and_a_chat_opens_as_a_chat(self):
        self.put("Jobs/j.md", "---\nstatus: done\n---\nlog")
        self.put("Conversations/c1.md", "chat")
        self.assertTrue(notes.read(self.cfg, "Jobs/j.md")["why"])
        self.assertEqual(notes.read(self.cfg, "Conversations/c1.md")["chat"], "c1")

    def test_the_notes_that_link_here_are_named(self):
        self.put("A.md", "x")
        self.put("B.md", "see [[A]]")
        self.assertEqual([n["path"] for n in notes.links(self.cfg, "A.md")["links"]], ["B.md"])

    def test_a_picture_is_found_beside_the_note_or_by_name_and_only_a_picture(self):
        self.put("Home/a.png", "", b"near")
        self.put("attachments/b.PNG", "", b"far")
        self.put("Home/x.txt", "no")
        (self.vault.parent / "out.png").write_bytes(b"no")
        self.assertEqual(notes.picture(self.cfg, "a.png", "Home/N.md"), ("image/png", b"near"))
        self.assertEqual(notes.picture(self.cfg, "b.png", "Home/N.md")[1], b"far")
        for name in ("x.txt", "../out.png", "../../out.png", "gone.png"):
            with self.subTest(name), self.assertRaises(ValueError):
                notes.picture(self.cfg, name, "Home/N.md")


class Writing(Case):
    def test_saving_keeps_the_files_own_line_endings_and_mark(self):
        self.put("W.md", "", b"\xef\xbb\xbfone\r\ntwo\r\n")
        got = notes.read(self.cfg, "W.md")
        self.assertEqual(got["text"], "one\ntwo\n")
        notes.save(self.cfg, "W.md", "one\nthree\n", got["version"])
        self.assertEqual((self.vault / "W.md").read_bytes(), b"\xef\xbb\xbfone\r\nthree\r\n")

    def test_a_note_changed_elsewhere_is_never_written_over(self):
        self.put("N.md", "first")
        got = notes.read(self.cfg, "N.md")
        self.put("N.md", "theirs")
        with self.assertRaises(notes.Changed):
            notes.save(self.cfg, "N.md", "mine", got["version"])
        self.assertEqual(self.text("N.md"), "theirs")
        (self.vault / "N.md").unlink()
        with self.assertRaises(notes.Changed):
            notes.save(self.cfg, "N.md", "mine", got["version"])

    def test_a_record_is_not_written_however_its_name_is_spelled(self):
        for real in ("Jobs/a.md", "Requests/a.md", "Conversations/a.md", "Projects/G/Jobs/a.md"):
            path = self.cfg.vault / real
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("As it was", "utf-8")
            version = notes._version(path.read_bytes())
            for asked in (real, real.lower(), real.upper()[:-3] + ".md", real.replace("/a.md", "./a.md")):
                with self.assertRaises(ValueError, msg=asked):
                    notes.save(self.cfg, asked, "- [ ] do anything", version)
                self.assertEqual(path.read_text("utf-8"), "As it was", asked)

    KEPT = ("private: true", "Private: yes", "private: true # me", "private: [true]", "private:", "private:\n  - true", "private: ja", "private: not yet",
            "  private: true", "private : true", '"private": true', "ai_context: exclude", "ai_context: Exclude", "AI_context: off", "ai_context: none  # never",
            "ai_context: exlude")
    OPEN = ("private: false", "Private: No", "private: false  # not yet", "private: null", "ai_context: explicit-links-only", "ai_context: include", "title: private", "x: 1")

    def test_a_header_means_what_it_says_however_it_is_written(self):
        from jcc import privacy
        from jcc.vault import parse_frontmatter
        header = lambda line: parse_frontmatter(f"---\n{line}\n---\nx")[0]
        for line in ("cloud_sync: false", "cloud_sync: False", "cloud_sync: no", "Cloud_sync: false", "cloud_sync: false  # mine", "cloud_sync: 'false'", "cloud_sync: maybe", "cloud_sync:"):
            self.assertTrue(privacy.stays_here(header(line)), line)
        for line in ("cloud_sync: true", "cloud_sync: Yes # fine", "title: false"):
            self.assertFalse(privacy.stays_here(header(line)), line)
        for line in self.KEPT:
            self.assertTrue(privacy.withheld(header(line)), line)
        for line in self.OPEN:
            self.assertFalse(privacy.withheld(header(line)), line)

    def test_the_list_of_chats_says_which_ones_stay_on_this_computer(self):
        from jcc.chats import Chats
        chats, want = Chats(self.cfg), {}
        source = self.cfg.vault / "Conversations" / "Imported" / "claude" / "a.md"
        source.parent.mkdir(parents=True)
        source.write_text("---\ncloud_sync: False\n---\nx", "utf-8")
        for line, stays in (("x: 1", False), ("cloud_sync: false", True), ("Cloud_sync: no  # mine", True), ("cloud_sync: true", False), ("imported_note: Conversations/Imported/claude/a.md", True)):
            cid = chats.create("Chat")["id"]
            path = self.cfg.vault / "Conversations" / (cid + ".md")
            path.write_text(path.read_text("utf-8").replace("---\n", "---\n" + line + "\n", 1), "utf-8")
            want[cid] = stays
        for _ in range(2):                                             # (read, and then as it was kept)
            self.assertEqual({row["id"]: row["stays_here"] for row in chats.list()}, want)
        source.write_text("---\ncloud_sync: true\n---\nx, and longer now", "utf-8")
        self.assertEqual(sum(row["stays_here"] for row in chats.list()), 2)

    def test_the_import_the_search_and_every_reader_for_an_ai_go_by_the_same_rule(self):
        from jcc import memory_conflicts, policy, privacy, work_history
        from jcc.vault import PrivateNoteError, Vault
        shapes = [("---\n%s\n---\n" % line, True) for line in self.KEPT] + [("---\n%s\n---\n" % line, False) for line in self.OPEN]
        shapes += [("\ufeff---\nprivate: true\n---\n", True), ("---  \r\nprivate: true\r\n---\r\n", True), ("---\ntitle: never closed\nprivate: true\n", True)]
        for n, (head, kept) in enumerate(shapes):
            folder, name = f"Projects/P{n}", f"Projects/P{n}/Memory"
            path = self.cfg.vault / folder / "Memory.md"
            path.parent.mkdir(parents=True, exist_ok=True)
            text = head + "The decision about quokkas number%d is to feed them. " % n + "Nothing else matters here at all, and that is that. " * 2
            path.write_bytes(text.encode("utf-8"))
            vault, says = Vault(self.cfg.vault), {}
            says["import"] = privacy.importable(path, self.cfg.vault, text.lstrip("\ufeff"))
            says["search"] = bool(memory_search.passages(self.cfg, "quokkas number%d" % n, None, 40, lambda rel: rel == name + ".md"))
            says["list for the AI"] = name + ".md" in {note.rel for note in vault.notes()}
            says["one note for the AI"] = True
            try:
                vault.note_for_ai(name)
            except PrivateNoteError:
                says["one note for the AI"] = False
            says["the AI's file tools"] = policy.path_problem(str(path), str(self.cfg.vault)) is None
            says["work history"] = "quokkas" in str(work_history.search(self.cfg, "number%d" % n))
            says["decisions"] = True
            try:
                memory_conflicts.read_source(self.cfg, name)
            except ValueError:
                says["decisions"] = False
            if "explicit-links-only" in head:                 # (read where a note or its owner points to it, never found by a search)
                self.assertFalse(says.pop("search"))
            self.assertEqual(says, dict.fromkeys(says, not kept), repr(head))
        hidden = self.cfg.vault / "Notes" / "private" / "Diary.md"
        hidden.parent.mkdir(parents=True)
        hidden.write_text("quokkas", "utf-8")
        self.assertIn("Private folder", policy.path_problem(str(hidden), str(self.cfg.vault)))
        self.assertIsNone(policy.path_problem(str(self.cfg.vault / "Notes" / "New.md"), str(self.cfg.vault)))

    def test_a_password_is_not_saved_into_a_note(self):
        self.put("N.md", "first")
        got = notes.read(self.cfg, "N.md")
        with self.assertRaisesRegex(ValueError, "password or key"):
            notes.save(self.cfg, "N.md", "password: hunter2222", got["version"])
        self.assertEqual(self.text("N.md"), "first")

    def test_a_new_note_has_a_name_any_computer_takes_and_never_replaces_one(self):
        self.assertEqual(notes.create(self.cfg, 'What: is/this? [[x]]')["path"], "Notes/What is this x.md")
        self.assertEqual(notes.create(self.cfg, "What is this x")["path"], "Notes/What is this x 2.md")
        self.assertEqual(notes.create(self.cfg, "CON")["path"], "Notes/CON note.md")
        self.assertEqual(notes.create(self.cfg, "a", "Jobs")["path"], "Notes/a.md")
        for bad in ("", " .. ", "///"):
            with self.assertRaises(ValueError):
                notes.create(self.cfg, bad)
        with self.assertRaises(ValueError):
            notes.create(self.cfg, "x", "../out")

    def test_a_renamed_note_takes_its_links_with_it(self):
        self.put("Ideas/Old.md", "me: [[Old]]")
        self.put("A.md", "[[Old]] [[Ideas/Old|shown]] [[old#Part]] [[Older]]")
        got = notes.rename(self.cfg, "Ideas/Old.md", "New")
        self.assertEqual(got["path"], "Ideas/New.md")
        self.assertEqual(self.text("A.md"), "[[New]] [[Ideas/New|shown]] [[New#Part]] [[Older]]")
        self.assertEqual(self.text("Ideas/New.md"), "me: [[New]]")

    def test_every_link_follows_also_while_the_index_is_still_being_filled(self):
        self.put("Ideas/Old.md", "x")
        for n in range(9):
            self.put(f"L{n}.md", "[[Old]]")
        with mock.patch.object(memory_search, "AT_ONCE", 2):
            notes.rename(self.cfg, "Ideas/Old.md", "New")
        self.assertEqual({self.text(f"L{n}.md") for n in range(9)}, {"[[New]]"})

    def test_a_link_that_could_mean_another_note_is_left_alone(self):
        self.put("Ideas/Same.md", "x")
        self.put("Work/Same.md", "y")
        self.put("A.md", "[[Same]] [[Ideas/Same]]")
        notes.rename(self.cfg, "Ideas/Same.md", "Other")
        self.assertEqual(self.text("A.md"), "[[Same]] [[Ideas/Other]]")

    def test_what_jarvis_needs_is_neither_renamed_nor_deleted(self):
        for rel in ("Inbox.md", "System/JARVIS Memory.md", "Projects/p/Memory.md"):
            self.put(rel, "x")
            with self.subTest(rel), mock.patch.object(workspace, "to_trash") as trash:
                for act in (lambda: notes.rename(self.cfg, rel, "y"), lambda: notes.remove(self.cfg, rel)):
                    with self.assertRaises(ValueError):
                        act()
                trash.assert_not_called()

    def test_deleting_goes_to_the_bin_or_does_not_happen(self):
        path = self.put("N.md", "x")
        with mock.patch.object(workspace, "to_trash", return_value=False), self.assertRaises(ValueError):
            notes.remove(self.cfg, "N.md")
        self.assertTrue(path.exists())
        with mock.patch.object(workspace, "to_trash", return_value=True) as trash:
            notes.remove(self.cfg, "N.md")
        trash.assert_called_once_with(path)


class Window(Case):
    def state(self, **turns):
        state = GuiState.__new__(GuiState)
        state.cfg = self.cfg
        state.assistant = SimpleNamespace(turns=turns, emit=mock.Mock())
        return state

    def test_links_open_in_jarvis_unless_obsidian_has_the_vault(self):
        state = self.state()
        self.assertEqual(state.obsidian_link("Jobs/a b.md"), "#note=Jobs/a%20b")
        other = self.vault.parent / "Mine"
        other.mkdir()
        with mock.patch.object(vaults, "known", return_value=[other]):
            self.cfg.vault = other
            self.assertEqual(state.obsidian_link("Inbox.md"), "obsidian://open?vault=Mine&file=Inbox")

    def test_a_change_made_elsewhere_is_an_answer_and_not_an_error(self):
        self.put("N.md", "x")
        self.assertIn("changed", self.state().notes_action({"action": "save", "path": "N.md", "text": "y", "version": "old"}))

    def test_the_notes_do_not_move_while_something_writes_in_them(self):
        self.assertEqual(self.state().vault_busy(), "")
        self.assertTrue(self.state(c=object()).vault_busy())
        self.put("Jobs/j.md", "---\nstatus: running\n---\n")
        self.assertTrue(self.state().vault_busy())

    def test_one_press_imports_and_the_window_is_told(self):
        source = self.vault.parent / "Mine"
        (source / "Private").mkdir(parents=True)
        (source / "Private" / "Secret.md").write_text("secret", "utf-8")
        (source / "Idea.md").write_text("an idea", "utf-8")
        state = self.state()
        with mock.patch.object(vaults, "prepare"):
            state.vault_action({"action": "import", "path": str(source)})
            vaults.RUN.thread.join(30)
        got = state.vault_action({"action": "status"})
        self.assertEqual((got["import"]["state"], got["import"]["added"], got["import"]["private"]), ("done", 1, 1))
        self.assertEqual(notes.listing(self.cfg, "idea")["notes"][0]["path"], "Idea.md")
        state.assistant.emit.assert_called_with("vault")

    def test_a_phone_that_may_only_chat_gets_no_notes_and_none_reaches_the_windows_own_actions(self):
        from jcc import phone_link
        link = phone_link.Hub.__new__(phone_link.Hub)
        link.cfg = self.cfg
        for level in ("chat", "computer"):
            with mock.patch.object(phone_link, "paired", return_value={"level": level}):
                for op in ("vault", "/api/notes", "/api/vault"):
                    self.assertEqual([line.get("error") for line in link.serve("phone", {"op": op, "action": "list"}, [], None)], ["unknown"])
        with mock.patch.object(phone_link, "paired", return_value={"level": "chat"}):      # (what a phone with more leave may read: tests/test_phone_rooms.py)
            for op in ("notes", "note"):
                self.assertEqual([line.get("error") for line in link.serve("phone", {"op": op, "path": "Idea.md"}, [], None)], ["level"])

    def test_notes_is_a_command_and_its_files_are_served(self):
        from jcc import gui
        self.assertIn("notes", [name for name, _ in mods.BUILTIN])
        page = gui.STATIC.read_text("utf-8")
        for name in ("/nova-notes.js", "/nova-notes.css"):
            self.assertIn(name, gui.SCRIPTS)
            self.assertIn(name, page)

    def test_the_private_folder_no_longer_promises_too_much(self):
        note = self.cfg.vault / "Private" / "README.md"
        for before, after in ((setup_vault.PRIVATE_BEFORE, setup_vault.PRIVATE), ("# My own words\n", "# My own words\n")):
            with self.subTest(before=before[:20]):
                note.parent.mkdir(parents=True, exist_ok=True)
                note.write_text(before, "utf-8")
                with mock.patch.object(setup_vault, "Engine"):
                    setup_vault.setup(self.cfg)
                self.assertEqual(note.read_text("utf-8"), after)

    def test_jarvis_own_first_notes_ask_for_no_other_app(self):
        with mock.patch.object(setup_vault, "Engine"):
            setup_vault.setup(self.cfg)
        self.assertNotIn("dataview", self.text("Dashboard.md"))
        self.assertFalse((self.vault / "System/Setup Guide.md").exists())

    def test_the_dashboard_made_for_obsidian_is_not_brought_over_but_an_own_one_is(self):
        for text, comes in ((setup_vault.DASHBOARD.format(jcc="C:/x/jcc.cmd") + "\n\n## JARVIS workspace\n\n- [[a]]\n", False), ("# My own page\n", True)):
            with self.subTest(comes=comes):
                source = self.vault.parent / f"Mine {comes}"
                source.mkdir()
                (source / "Dashboard.md").write_text(text, "utf-8")
                with mock.patch.object(vaults, "prepare"):
                    vaults.start(self.cfg, str(source))
                    vaults.RUN.thread.join(30)
                self.assertEqual((self.vault / "Dashboard.md").exists(), comes)

    def test_going_back_says_whether_notes_are_waiting_in_jarvis_own_vault(self):
        other = self.vault.parent / "Mine"
        other.mkdir()
        self.assertEqual(vaults.status(self.cfg)["kept"], 0)
        self.cfg.vault = other
        self.assertEqual(vaults.status(self.cfg)["kept"], 0)
        with mock.patch.object(vaults, "own", return_value=self.vault.parent / "never made"):       # (always used with Obsidian)
            self.assertEqual(vaults.status(self.cfg)["kept"], 0)
        self.put("Notes/Idea.md", "x")
        self.assertEqual(vaults.status(self.cfg)["kept"], 1)


if __name__ == "__main__":
    unittest.main()
