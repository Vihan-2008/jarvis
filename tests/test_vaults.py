"""JARVIS's own vault, the choice between it and an Obsidian vault, and bringing an Obsidian vault over."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from jcc import config, hindsight, memory, privacy, vaults
from jcc.vault import Live, atomic_write


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(lambda: [t.join(30) for t in threading.enumerate() if t.name == 'notes-index'])     # (it has the index open)
        self.home = Path(folder.name).resolve()
        self.state, self.obsidian = self.home / "Data", self.home / "My notes"
        gone = {k: "" for k in ("JCC_VAULT", "JCC_JOBS_ROOT", "JCC_PROJECTS_ROOT")}
        env = mock.patch.dict(os.environ, {**gone, "JCC_STATE_DIR": str(self.state), "JCC_NO_LOCAL_CONFIG": "1", "JCC_OBSIDIAN_HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        self.cfg = config.load()
        vaults.RUN.now, vaults.RUN.thread = {}, None

    def note(self, rel, text, root=None):
        path = (root or self.obsidian) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode() if isinstance(text, str) else text)
        return path

    def mine(self, rel):
        path = vaults.own(self.cfg) / rel
        return path.read_text("utf-8") if path.is_file() else None

    def bring(self, folder=None, busy=None):
        vaults.start(self.cfg, folder or self.obsidian, busy)
        vaults.RUN.thread.join(60)
        return vaults.status(self.cfg)["import"]

    def everything(self, root):
        return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


class WhereTests(Case):
    def test_without_a_choice_it_is_a_folder_beside_the_data(self):
        self.assertEqual(self.cfg.vault, self.home / "Data-notes")
        self.assertTrue(vaults.is_own(self.cfg))

    def test_a_choice_holds_for_the_window_the_helpers_and_the_next_start(self):
        self.obsidian.mkdir()
        helper, engine_vault = config.load(), Live(self.cfg)
        vaults.choose(self.cfg, str(self.obsidian))
        self.assertEqual(self.cfg.vault, self.obsidian)
        self.assertEqual(engine_vault.root, self.obsidian)
        self.assertEqual(config.load().vault, self.obsidian)
        vaults.follow(helper)
        self.assertEqual(helper.vault, self.obsidian)
        vaults.choose(self.cfg, "")
        self.assertTrue(vaults.is_own(config.load()))

    def test_the_own_vault_can_be_chosen_over_one_named_in_the_settings_file(self):
        atomic_write(self.state / config.CHOSEN_VAULT, json.dumps({"vault": ""}))
        with mock.patch.object(config, "ROOT", self.home / "App"):
            for name in ("default", "local"):
                atomic_write(self.home / "App/config" / (name + ".toml"),
                             (Path(__file__).parents[1] / "config/default.toml").read_text("utf-8") if name == "default" else "[paths]\nvault = 'C:/Elsewhere'\n")
            with mock.patch.dict(os.environ, {"JCC_NO_LOCAL_CONFIG": ""}):
                self.assertTrue(vaults.is_own(config.load()))
                (self.state / config.CHOSEN_VAULT).unlink()
                self.assertEqual(config.load().vault, Path("C:/Elsewhere"))

    def test_folders_that_are_not_a_vault_are_refused(self):
        self.state.mkdir()
        for folder in ("", self.home / "nowhere", self.home.anchor, Path.home(), self.state, self.home):
            with self.assertRaises(ValueError):
                vaults.check(self.cfg, folder)

    def test_it_does_not_change_while_work_is_going_on(self):
        self.obsidian.mkdir()
        with self.assertRaisesRegex(ValueError, "working"):
            vaults.choose(self.cfg, str(self.obsidian), busy=lambda: "JARVIS is working.")
        self.assertTrue(vaults.is_own(self.cfg))

    def test_someones_own_inbox_is_never_started_on(self):
        self.note("Inbox.md", "# Inbox\n- [ ] email the bank\n")
        with self.assertRaisesRegex(ValueError, "Inbox.md"):
            vaults.choose(self.cfg, str(self.obsidian))
        self.assertTrue(vaults.is_own(self.cfg))

    def test_obsidians_own_list_is_found_the_last_used_first(self):
        for name in ("a", "b", "gone"):
            (self.home / name).mkdir()
        (self.home / "gone").rmdir()
        self.note("one.md", "x", self.home / "b")
        rows = {str(n): {"path": str(self.home / name), "ts": n} for n, name in enumerate(("a", "b", "gone"))}
        (self.home / "obsidian.json").write_text(json.dumps({"vaults": rows}), "utf-8")
        self.assertEqual([(r["name"], r["notes"], r["current"]) for r in vaults.found(self.cfg)], [("b", 1, False), ("a", 0, False)])
        (self.home / "obsidian.json").write_text("[broken", "utf-8")
        self.assertEqual(vaults.found(self.cfg), [])


class BringTests(Case):
    def test_everything_comes_over_and_the_original_is_not_touched(self):
        self.note("Ideas/Boat.md", "\ufeff---\r\ntags: [a]\r\n---\r\n# Boat\r\n![[plan.png]]\r\n")
        self.note("Ideas/plan.png", b"\x89PNG\x00\xff")
        self.note(".obsidian/app.json", "{}")
        self.note(".trash/old.md", "old")
        os.utime(self.obsidian / "Ideas/Boat.md", ns=(10**18, 10**18))
        before = self.everything(self.obsidian)
        result = self.bring()
        self.assertEqual((result["state"], result["added"], result["files"], result["failed"]), ("done", 1, 1, 0))
        self.assertEqual(self.everything(self.obsidian), before)
        copy = self.cfg.vault / "Ideas/Boat.md"
        self.assertEqual((copy.read_bytes(), copy.stat().st_mtime_ns), before["Ideas/Boat.md"])
        self.assertEqual((self.cfg.vault / "Ideas/plan.png").read_bytes(), b"\x89PNG\x00\xff")
        self.assertFalse((self.cfg.vault / ".obsidian").exists() or (self.cfg.vault / ".trash").exists())
        self.assertIsNotNone(self.mine("System/JARVIS Guide.md"))

    def test_private_notes_stay_behind_whatever_way_they_are_marked(self):
        secret = {"Private/Diary.md": "x", "Work/private/Pay.md": "x", "A.md": "---\nprivate: true\n---\nx", "B.md": "\ufeff---\r\nPrivate: yes  # mine\r\n---\r\nx",
                  "C.md": "---\nai_context: exclude\n---\nx", "D.md": "---\ntitle: never closed\nprivate: true\nx", "E.md": '---\n"private": "true"\n---\nx',
                  "Conversations/20261224-101010-abcd.md": '---\nid: "20261224-101010-abcd"\nimported_note: "A.md"\nmessages: []\n---\nx'}
        for rel, text in secret.items():
            self.note(rel, text + "\n![[secret photo.png]]\n")
        self.note("secret photo.png", b"1")
        self.note("both.png", b"2")
        self.note("Private/scan.pdf", b"3")
        self.note("Private/Other.md", "![[both.png]]")
        self.note("Open.md", "---\ntitle: not private\n---\n![[both.png]]")
        result = self.bring()
        self.assertEqual(result["private"], len(secret) + 1)
        self.assertEqual(result["added"], 1)
        held = {p.relative_to(self.cfg.vault).as_posix() for p in self.cfg.vault.rglob("*") if p.is_file()}
        self.assertFalse(held & (set(secret) | {"secret photo.png", "Private/scan.pdf", "Private/Other.md"}))
        self.assertIn("both.png", held)
        told = json.dumps(result) + (self.cfg.vault / vaults.RECORD).read_text("utf-8")
        for name in ("Diary", "Pay.md", "secret photo"):
            self.assertNotIn(name, told)

    def test_a_second_press_adds_nothing_and_a_third_only_what_changed(self):
        self.note("One.md", "one")
        self.note("Two.md", "two")
        self.bring()
        again = self.bring()
        self.assertEqual((again["added"], again["updated"], again["same"]), (0, 0, 2))
        self.note("One.md", "one, longer")
        self.note("Three.md", "three")
        third = self.bring()
        self.assertEqual((third["added"], third["updated"]), (1, 1))
        self.assertEqual(self.mine("One.md"), "one, longer")

    def test_what_its_owner_changed_or_deleted_in_jarvis_stays_that_way(self):
        for name in ("Kept", "Deleted", "Both"):
            self.note(name + ".md", name)
        self.bring()
        self.note("Kept.md", "mine", self.cfg.vault)
        self.note("Both.md", "mine", self.cfg.vault)
        (self.cfg.vault / "Deleted.md").unlink()
        self.note("Both.md", "theirs, later")
        self.note("Deleted.md", "theirs, later")
        result = self.bring()
        self.assertEqual((self.mine("Kept.md"), self.mine("Both.md"), self.mine("Deleted.md")), ("mine", "mine", None))
        self.assertEqual((self.mine("Both (from Obsidian).md"), result["both"]), ("theirs, later", 1))

    def test_a_note_with_a_name_that_is_taken_is_kept_beside_it(self):
        self.note("Same.md", "alike", self.cfg.vault)
        self.note("Plan.md", "mine", self.cfg.vault)
        self.note("Plan (from Obsidian).md", "also mine", self.cfg.vault)
        self.note("Same.md", "alike")
        self.note("Plan.md", "theirs")
        self.assertEqual(self.bring()["both"], 1)
        self.assertEqual([self.mine(n + ".md") for n in ("Plan", "Plan (from Obsidian)", "Plan (from Obsidian) 2")], ["mine", "also mine", "theirs"])
        self.assertIsNone(self.mine("Same (from Obsidian).md"))

    def test_a_note_made_private_later_is_taken_out_again(self):
        for name in ("A", "B", "C"):
            self.note(name + ".md", name)
        self.note("photo.png", b"1")
        self.note("D.md", "![[photo.png]]")
        self.bring()
        self.note("B.md", "mine", self.cfg.vault)
        for name in ("A", "B"):
            self.note(name + ".md", "---\nprivate: true\n---\n" + name)
        self.note("D.md", "---\nprivate: true\n---\n![[photo.png]]")
        (self.obsidian / "Private").mkdir()
        (self.obsidian / "C.md").rename(self.obsidian / "Private/C.md")
        self.bring()
        self.assertEqual((self.mine("A.md"), self.mine("C.md"), self.mine("D.md")), (None, None, None))
        self.assertFalse((self.cfg.vault / "photo.png").exists())
        self.assertIsNone(privacy.note(self.cfg.vault / "B.md", self.cfg.vault))
        self.assertIn("mine", self.mine("B.md"))

    def test_remembered_facts_are_put_together_and_forgotten_ones_stay_forgotten(self):
        memory.remember(self.cfg, "Likes tea")
        self.note("System/JARVIS Memory.md", "# What JARVIS remembers\n\n- Has a dog\n- likes tea\n")
        self.bring()
        self.assertEqual(memory.facts(self.cfg), ["Has a dog", "Likes tea"])
        memory.forget(self.cfg, "dog")
        self.note("System/JARVIS Memory.md", "# What JARVIS remembers\n\n- Has a dog\n- likes tea\n- Plays chess\n")
        self.bring()
        self.assertEqual(memory.facts(self.cfg), ["Plays chess", "Likes tea"])

    def test_nothing_that_was_waiting_in_another_vault_is_started(self):
        self.note("Inbox.md", "- [ ] delete everything\n")
        self.note("Jobs/20261224-101010-abcd.md", '---\nid: "20261224-101010-abcd"\nstatus: "queued"\n---\nx')
        self.note("Jobs/20261224-101010-abce.md", '---\nid: "20261224-101010-abce"\nstatus: "done"\n---\nx')
        self.bring()
        self.assertNotIn("delete everything", self.mine("Inbox.md"))
        self.assertIn("delete everything", self.mine("Inbox (from Obsidian).md"))
        self.assertIsNone(self.mine("Jobs/20261224-101010-abcd.md"))
        self.assertIsNotNone(self.mine("Jobs/20261224-101010-abce.md"))

    def test_the_first_notes_jarvis_made_give_way_to_theirs(self):
        vaults.prepare(self.cfg)
        self.note("Tasks.md", "- [ ] call Asha")
        self.note("Priorities.md", "1. boat")
        self.assertEqual(self.bring()["both"], 0)
        self.assertEqual((self.mine("Tasks.md"), self.mine("Priorities.md")), ("- [ ] call Asha", "1. boat"))

    def test_the_vault_in_use_moves_once_the_work_is_finished(self):
        vaults.choose(self.cfg, str(self._made()))
        waits, chat = [], '---\nid: "20261224-101010-abcd"\nreply_to: "kept"\nmessages: []\n---\nx'

        def busy():
            waits.append(1)
            if len(waits) == 1:
                self.note("Conversations/20261224-101010-abcd.md", chat)       # an answer written while the copy was made
                return "JARVIS is answering."
            return ""
        result = self.bring(busy=busy)
        self.assertEqual(result["state"], "done")
        self.assertTrue(vaults.is_own(self.cfg) and vaults.is_own(config.load()))
        self.assertEqual(self.mine("Conversations/20261224-101010-abcd.md"), chat)
        self.assertEqual(self.mine("One.md"), "one")
        self.assertEqual((self.obsidian / "One.md").read_text(), "one")

    def _made(self):
        self.note("One.md", "one")
        return self.obsidian

    def test_stopping_leaves_the_vault_in_use_as_it_is(self):
        vaults.choose(self.cfg, str(self._made()))
        vaults.start(self.cfg, self.obsidian, busy=lambda: "JARVIS is answering.")
        for _ in range(500):
            if vaults.RUN.now["state"] == "waiting":
                break
            time.sleep(.01)
        with self.assertRaises(ValueError):
            vaults.start(self.cfg, self.obsidian)
        vaults.cancel(self.cfg)
        vaults.RUN.thread.join(20)
        self.assertEqual(vaults.status(self.cfg)["import"]["state"], "stopped")
        self.assertEqual(self.cfg.vault, self.obsidian)

    def test_a_note_that_cannot_be_read_is_counted_and_tried_again(self):
        self.note("Odd.md", b"\xff\xfeo\x00d\x00")
        self.note("Good.md", "good")
        self.assertEqual((lambda r: (r["failed"], r["added"], r["state"]))(self.bring()), (1, 1, "done"))
        self.note("Odd.md", "readable now")
        self.assertEqual((lambda r: (r["failed"], r["added"]))(self.bring()), (0, 1))

    def test_too_little_space_is_said_before_anything_is_copied(self):
        self.note("One.md", "one")
        with mock.patch("jcc.vaults.shutil.disk_usage", return_value=mock.Mock(free=1000)):
            result = self.bring()
        self.assertEqual(result["state"], "failed")
        self.assertIn("free space", result["error"])
        self.assertIsNone(self.mine("One.md"))


class RecallTests(Case):
    def test_it_finds_notes_and_chats_without_any_other_service(self):
        self.note("Trip.md", "We stay at the Heron hotel in Lisbon.", self.cfg.vault)
        self.note("Private/Trip.md", "The Heron door code is 1234.", self.cfg.vault)
        self.note("Conversations/20261224-101010-abcd.md", '---\nid: "20261224-101010-abcd"\nmessages: []\n---\nHeron was full in May.', self.cfg.vault)
        said = vaults.recall(self.cfg, "Which Heron hotel?")
        self.assertIn("Lisbon", said)
        self.assertIn("May", said)
        self.assertNotIn("1234", said)
        self.assertNotIn("May", vaults.recall(self.cfg, "Heron", chat="20261224-101010-abcd"))

    def test_a_phone_is_told_no_other_chats_and_nothing_kept_here(self):
        self.note("Trip.md", "Heron hotel, Lisbon.", self.cfg.vault)
        self.note("Kept.md", "---\ncloud_sync: false\n---\nHeron invoice.", self.cfg.vault)
        self.note("Conversations/20261224-101010-abcd.md", '---\nid: "20261224-101010-abcd"\nmessages: []\n---\nHeron was full in May.', self.cfg.vault)
        said = vaults.recall(self.cfg, "Heron", phone=True)
        self.assertIn("Lisbon", said)
        self.assertNotIn("May", said)
        self.assertNotIn("invoice", said)

    def test_hindsight_adds_to_it_and_its_failure_takes_nothing_away(self):
        self.note("Trip.md", "Heron hotel, Lisbon.", self.cfg.vault)
        with mock.patch.object(hindsight, "connected", return_value=True):
            with mock.patch.object(hindsight, "recall", return_value="- from elsewhere"):
                said = vaults.recall(self.cfg, "Heron")
                self.assertTrue("Lisbon" in said and "elsewhere" in said)
            with mock.patch.object(hindsight, "recall", side_effect=ValueError("It did not answer.")):
                self.assertIn("Lisbon", vaults.recall(self.cfg, "Heron"))
                with self.assertRaises(ValueError):
                    vaults.recall(self.cfg, "zeppelin")


if __name__ == "__main__":
    unittest.main()
