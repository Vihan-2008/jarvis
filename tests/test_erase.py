"""Deleting a chat for good (jcc/erase.py). Every chat, job and fact here is made up."""
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from jcc import artifacts, assistant, config, decide, erase, hindsight, history, improve, library, memory, memory_search, receipts, restorepoints, vaults
from jcc.chats import Chats, erased, mark_of
from jcc.reminders import Reminders
from jcc.vault import Vault, render_note
from tests.helpers import EngineTestCase
from tests.test_assistant_voice import AssistantCase, FakeClaude
from tests.test_gui import GuiTestCase

SECRET = "zebrawaffle"                       # in everything the chat leaves behind, and nowhere else


class EraseCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.chats, self.notes = Chats(self.cfg), Vault(self.cfg.vault)
        self.homes = Path(tempfile.mkdtemp(prefix="jcc-test-agents-"))
        self.addCleanup(shutil.rmtree, self.homes, True)
        # (Not mock.patch.dict: undone after tearDown, it would bring back the settings tearDown removed.)
        self.addCleanup(os.environ.__setitem__, "JCC_AGENT_HOMES", os.environ["JCC_AGENT_HOMES"])
        os.environ["JCC_AGENT_HOMES"] = str(self.homes)
        self.addCleanup(improve.of(self.cfg).close if hasattr(improve.Improver, "close") else lambda: None)

    def chat(self, title=SECRET, **more):
        return self.chats.create(title, **more)["id"]

    def say(self, cid, asked, answered, **more):
        rid = receipts.new_id()
        self.chats.update(cid, message={"role": "user", "content": asked, "receipt": rid, **{k: more.pop(k) for k in ("image_ids", "doc_ids") if k in more}})
        self.chats.update(cid, message={"role": "assistant", "content": answered, "receipt": rid, "status": "done", "agent": "claude", "model": "opus", **more})
        self.file(self.vault / receipts.receipt_rel(rid), asked)
        return rid

    def file(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
        return path

    def left(self, word=SECRET):
        """Every file of this test that still holds the word, in its name or anywhere in it."""
        found = []
        for root in (self.vault, self.state, self.jobs_root, self.homes):
            for path in root.rglob("*") if root.exists() else []:
                if path.is_file() and (word.encode() in path.read_bytes().lower() or word in str(path.relative_to(root)).lower()):
                    found.append(path.relative_to(root).as_posix())
        return sorted(found)

    def job(self, cid, rid, status="done", **fm):
        self.notes.write(f"Jobs/{rid}.md", render_note({"id": rid, "kind": "job", "task": SECRET, "context": SECRET, "chat_id": cid, "status": status, **fm}, SECRET))


class TestGone(EraseCase):
    def test_nothing_with_its_words_is_left_and_other_chats_are_as_they_were(self):
        cid, other = self.chat(), self.chat("Holiday")
        shared, alone = hashlib.sha256(b"a").hexdigest() + ".png", hashlib.sha256(b"b").hexdigest() + ".png"
        document = hashlib.sha256(b"c").hexdigest()
        for name in (shared, alone):
            self.file(self.state / "image-inputs" / name, "picture " + ("" if name == shared else SECRET))
        self.file(self.state / "doc-inputs" / document / "text.md", SECRET)
        self.file(self.state / "pictures" / ("ab" * 8 + ".jpg"), SECRET)
        rid = self.say(cid, f"tell me about {SECRET}", f"A {SECRET} is a cake. ![picture](jarvis-image:{'ab' * 8})\n\nFile: {SECRET}.html\n```html\n<!doctype html>\n<html>\n<body>\n{SECRET}\n</body>\n</html>\n```",
                       image_ids=[shared, alone], doc_ids=[document], review="r20261224-010203-abcd")
        kept = self.say(other, "where shall we go", "To the sea.", image_ids=[shared])
        self.file(self.jobs_root / rid / "live.jsonl", SECRET)
        self.file(self.jobs_root / kept / "live.jsonl", "sea")
        self.file(self.state / "reviews" / "r20261224-010203-abcd.json", SECRET)
        self.file(self.state / "reviews" / "r20261224-010203-abcd" / "1.jpg", SECRET)
        # a job that only talked, and one that changed a project
        talk, code = receipts.new_id(), receipts.new_id()
        for one in (talk, code):
            self.chats.update(cid, message={"role": "assistant", "content": "Done", "receipt": one, "status": "done", "job": True, "task": SECRET})
        self.job(cid, talk, kind="chat", project_key="none")
        self.job(cid, code, project_key="cakes", merged="a" * 40)
        self.file(self.jobs_root / talk / "job.json", SECRET)
        self.file(self.jobs_root / code / "TASK.md", SECRET)
        self.file(self.jobs_root / code / "repo" / "cake.py", "print('hello')")
        self.file(self.vault / f"Projects/cakes/Jobs/{code}.md", SECRET)
        self.file(self.vault / "Projects/cakes/Recent work.md", f"# Recent\n\n- [[Jobs/{code}]]: {SECRET} done\n- [[Jobs/20250101-010101-abcd]]: bread\n")
        self.file(self.jobs_root / "chat-sessions" / cid / "notes.txt", SECRET)
        self.file(self.state / "sessions" / f"chat-{cid}.json", SECRET)
        # what the coding agents recorded, and a session of the owner's own
        place = self.jobs_root / "chat-sessions" / cid
        munged = "".join(c if c.isalnum() else "-" for c in str(place))
        record = json.dumps({"type": "user", "cwd": str(place), "text": SECRET}) + "\n"
        self.file(self.homes / "claude/projects" / munged / "11111111.jsonl", record)
        day = time.strftime("%Y/%m/%d")
        self.file(self.homes / "codex/sessions" / day / "rollout-1.jsonl", json.dumps({"type": "session_meta", "payload": {"cwd": str(self.jobs_root / code / 'repo'), "x": SECRET}}) + "\n")
        alike = self.file(self.homes / "claude/projects" / (munged + "-2") / "22222222.jsonl", json.dumps({"cwd": str(place) + "-2"}) + "\n")
        mine = self.file(self.homes / "codex/sessions" / day / "rollout-2.jsonl", json.dumps({"payload": {"cwd": str(self.homes)}}) + "\nmy own work\n")
        copy = history.mirror_id("Claude Code local", "11111111")
        key = hashlib.sha256(b"Claude Code local11111111").hexdigest()[:24]
        self.file(self.vault / f"Conversations/Local/Claude Code local/{key}.md", SECRET)
        history.mirror_chat(self.cfg, "Claude Code local", "11111111", SECRET, [{"role": "user", "content": SECRET}], f"Conversations/Local/Claude Code local/{key}.md")
        # what was remembered, organized, decided, logged
        memory.remember(self.cfg, f"The user likes {SECRET}", cid)
        memory.remember(self.cfg, "The user likes tea", other)
        self.file(self.state / "memory-versions" / "aa-bb.json", json.dumps({"source": "System/JARVIS Memory.md", "body": f"- The user likes {SECRET}\n- The user likes tea\n"}))
        library.star(self.cfg, cid, True)
        point = restorepoints.create(self.cfg)["id"]
        learned = improve.of(self.cfg)
        learned.store.write(("insert into answers (id, at, chat, kind) values (?,?,?,?)", ("x", 1.0, cid, SECRET)))
        learned.settle()
        library.star(self.cfg, other, True)
        now = time.time()
        rows = [{"id": "1", "at": now, "text": f"tell me about {SECRET}", "context": {}}, {"id": "2", "at": now - 900, "text": "stop", "context": {}}]
        for name in ("decisions.jsonl", "decisions-labels.jsonl"):
            self.file(self.state / name, "".join(json.dumps(row) + "\n" for row in rows))
        asked = next(m["at"] for m in self.chats.get(cid)["messages"] if m["role"] == "user")
        self.file(self.state / "assistant-log.jsonl", json.dumps({"at": asked, "tool": "open", "said": SECRET}) + "\n" + json.dumps({"at": asked - 900, "tool": "open", "said": "music"}) + "\n")
        self.file(self.vault / "System/routing-log.jsonl", json.dumps({"id": rid, "request": SECRET}) + "\n" + json.dumps({"id": kept, "request": "sea"}) + "\n")
        self.file(self.state / "phone-files" / "message-1" / ".chat", cid)
        self.file(self.state / "phone-files" / "message-1" / "1 cake.txt", SECRET)
        artifacts.sync_chat(self.cfg, self.chats.get(cid))
        self.assertTrue(artifacts._index(self.cfg), "the page it made is in the library")
        self.assertTrue(memory_search.search(self.cfg, SECRET), "the notes' search knows the chat")

        self.assertGreater(erase.delete(self.cfg, cid)["until"], now + 3600)
        self.assertFalse([rel for rel, _ in memory_search.search(self.cfg, SECRET) if rel.startswith("Conversations/" + cid)], "out of every search at once")
        self.assertEqual(erase.now(self.cfg, [cid]), {"erased": 1, "waiting": 0, "why": ""})

        self.assertEqual(self.left(), [])
        self.assertEqual(mark_of(self.cfg, cid), {"state": "erased", "requests": [rid, talk, code]}, "only numbers stay")
        self.assertTrue(erased(self.cfg, copy), "the copy of the agents' own record does not come back either")
        self.assertEqual([m["content"] for m in self.chats.get(other)["messages"]], ["where shall we go", "To the sea."])
        self.assertTrue((self.state / "image-inputs" / shared).exists(), "another chat uses this picture")
        self.assertEqual(memory.facts(self.cfg), ["The user likes tea"])
        self.assertTrue(alike.exists(), "a folder whose name only begins the same is not this chat's")
        self.assertIn("my own work", mine.read_text("utf-8"))
        self.assertTrue((self.jobs_root / kept / "live.jsonl").exists())
        self.assertEqual(set(library.preferences(self.cfg)["chats"]), {other})
        self.assertNotIn(cid, restorepoints.read(self.cfg, point)["files"]["library.json"]["content"])
        self.assertIn("stop", (self.state / "decisions.jsonl").read_text("utf-8"))
        self.assertIn("music", (self.state / "assistant-log.jsonl").read_text("utf-8"))
        self.assertIn("bread", (self.vault / "Projects/cakes/Recent work.md").read_text("utf-8"))
        self.assertTrue((self.jobs_root / code / "repo" / "cake.py").exists(), "code made for a project stays")
        note = erase._job(self.cfg, code)
        self.assertEqual((note["merged"], note["project_key"], note["task"]), ("a" * 40, "cakes", erase.GONE), "and can still be undone")

    def test_an_owners_own_version_of_a_thing_stays_and_the_rest_goes(self):
        cid = self.chat()
        self.say(cid, "make two pages", "File: one.html\n```html\n<!doctype html>\n<html>\n<body>\none\n</body>\n</html>\n```\n\nFile: two.html\n```html\n<!doctype html>\n<html>\n<body>\ntwo\n</body>\n</html>\n```")
        artifacts.sync_chat(self.cfg, self.chats.get(cid))
        ids = {row["title"]: ident for ident, row in artifacts._index(self.cfg).items()}
        self.assertEqual(len(ids), 2)
        mine = next(iter(ids.values()))
        record = artifacts._load(self.cfg, mine)
        artifacts._save(self.cfg, {**record, "versions": [*record["versions"], {**record["versions"][-1], "by": "you", "code": "<html>mine</html>"}]})
        erase.delete(self.cfg, cid)
        erase.now(self.cfg, [cid])
        self.assertEqual(list(artifacts._index(self.cfg)), [mine])
        self.assertIn("mine", artifacts._read(self.cfg, mine)["versions"][-1]["code"], "and it can be opened")

    def test_the_chats_of_its_pieces_of_work_go_with_it_and_come_back_with_it(self):
        cid = self.chat()
        child = self.chat("Piece " + SECRET, parent=cid)
        self.say(child, SECRET, SECRET)
        erase.delete(self.cfg, cid)
        self.assertEqual(self.chats.deleted_ids(), {cid, child})
        self.assertEqual([row["id"] for row in erase.listing(self.cfg)["chats"]], [cid], "shown as one")
        erase.restore(self.cfg, cid)
        self.assertEqual(self.chats.deleted_ids(), set())
        erase.delete(self.cfg, cid)
        erase.now(self.cfg, [cid])
        self.assertEqual(self.left(), [])


class TestUndo(EraseCase):
    def test_a_day_to_bring_it_back_then_it_is_gone(self):
        cid = self.chat()
        self.say(cid, SECRET, SECRET)
        until = erase.delete(self.cfg, cid)["until"]
        self.assertEqual(erase.sweep(self.cfg, clock=lambda: until - 5)["erased"], 0)
        erase.restore(self.cfg, cid)
        self.assertEqual(len(self.chats.get(cid)["messages"]), 2)
        self.assertEqual(erase.sweep(self.cfg, clock=lambda: until + 5)["erased"], 0, "a chat that was brought back stays")
        until = erase.delete(self.cfg, cid)["until"]
        self.assertEqual(erase.sweep(self.cfg, clock=lambda: until + 5)["erased"], 1)
        with self.assertRaisesRegex(ValueError, "for good"):
            erase.restore(self.cfg, cid)
        with self.assertRaisesRegex(ValueError, "for good"):
            self.chats.set_deleted(cid, False)
        with self.assertRaisesRegex(ValueError, "for good"):
            self.chats.save({"id": cid, "title": "x", "messages": []})
        self.assertEqual(self.left(), [])

    def test_chats_deleted_before_are_only_offered(self):
        old, hidden, fresh = self.chat(), self.chat("[typed] hello"), self.chat("New one")
        chat = self.chats.get(hidden)
        self.chats.save({**chat, "source": "Claude Code local"})
        self.chats.set_deleted(old, True)
        self.chats.set_deleted(hidden, True)
        until = erase.delete(self.cfg, fresh)["until"]
        self.assertEqual(erase.sweep(self.cfg, clock=lambda: until - 9)["erased"], 0)
        self.assertTrue((self.vault / f"Conversations/{old}.md").exists(), "never by itself, however old")
        found = erase.listing(self.cfg)
        self.assertEqual(({row["id"] for row in found["chats"]}, found["earlier"]), ({old, fresh}, 1), "one JARVIS hid by itself was not deleted by anyone")
        self.assertEqual(erase.now(self.cfg, "earlier")["erased"], 1)
        self.assertFalse((self.vault / f"Conversations/{old}.md").exists())
        self.assertTrue((self.vault / f"Conversations/{fresh}.md").exists())
        self.assertTrue((self.vault / f"Conversations/{hidden}.md").exists())

    def test_a_chat_marked_private_can_be_cleared_out_too_and_is_not_named(self):
        cid = self.chat()
        self.say(cid, SECRET, SECRET)
        self.chats.set_deleted(cid, True)
        note = self.vault / f"Conversations/{cid}.md"
        note.write_text(note.read_text("utf-8").replace("---\n", "---\nprivate: true\n", 1), "utf-8")
        self.assertEqual([row["title"] for row in erase.listing(self.cfg)["chats"]], ["A private chat"])
        self.assertEqual(erase.now(self.cfg, "earlier")["erased"], 1)
        self.assertEqual(self.left(), [])

    def test_only_a_deleted_chat_can_be_erased(self):
        cid = self.chat()
        for wrong in ([cid], [], None, ["../../x"], "all"):
            with self.assertRaises(ValueError):
                erase.now(self.cfg, wrong)
        self.assertTrue(self.chats.get(cid))


class TestInTheWay(EraseCase):
    def test_work_that_is_going_on_or_undecided_comes_first(self):
        cid, rid = self.chat(), receipts.new_id()
        self.chats.update(cid, message={"role": "assistant", "content": "Working", "receipt": rid, "status": "running", "job": True})
        self.job(cid, rid, status="running", project_key="cakes")
        with self.assertRaisesRegex(ValueError, "still working"):
            erase.delete(self.cfg, cid)
        self.assertFalse(self.chats.is_deleted(cid))
        self.job(cid, rid, status="needs_approval", project_key="cakes")
        self.file(self.jobs_root / rid / "repo" / "a.py", "x")
        with self.assertRaisesRegex(ValueError, "not kept or thrown away"):
            erase.delete(self.cfg, cid)
        self.chats.set_deleted(cid, True)
        got = erase.now(self.cfg, [cid])
        self.assertEqual((got["erased"], got["waiting"]), (0, 1))
        self.assertTrue((self.jobs_root / rid / "repo" / "a.py").exists())

    def test_a_file_in_use_leaves_the_note_and_it_is_finished_later(self):
        cid = self.chat()
        rid = self.say(cid, SECRET, SECRET)
        self.file(self.jobs_root / rid / "live.jsonl", SECRET)
        erase.delete(self.cfg, cid)
        real = shutil.rmtree

        def held(path, **more):
            if str(path).endswith(rid):
                raise PermissionError("in use")
            return real(path, **more)
        with mock.patch.object(erase.shutil, "rmtree", held):
            self.assertEqual(erase.now(self.cfg, [cid])["waiting"], 1)
        self.assertNotIn(SECRET, json.dumps(mark_of(self.cfg, cid)), "what is left to do is kept as numbers, not as words")
        self.assertEqual(erase.listing(self.cfg)["finishing"], 1)
        with self.assertRaisesRegex(ValueError, "for good"):
            erase.restore(self.cfg, cid)
        self.assertEqual(erase.sweep(self.cfg)["erased"], 1)
        self.assertEqual(self.left(), [])

    def test_a_note_that_cannot_be_read_is_not_taken_for_an_empty_one(self):
        cid = self.chat()
        self.say(cid, SECRET, SECRET)
        erase.delete(self.cfg, cid)
        with mock.patch.object(erase, "_chat", side_effect=PermissionError("in use")):
            self.assertEqual(erase.now(self.cfg, [cid])["waiting"], 1)
        self.assertEqual(mark_of(self.cfg, cid)["state"], "undo")
        self.assertEqual(erase.now(self.cfg, [cid])["erased"], 1)

    def test_nothing_outside_jarvis_s_folders_is_ever_removed(self):
        outside = Path(tempfile.mkdtemp(prefix="jcc-test-outside-"))
        self.addCleanup(shutil.rmtree, outside, True)
        precious = self.file(outside / "precious.txt", "mine")
        cid = self.chat()
        rid = self.say(cid, "a", "b")
        inner = self.say(cid, "c", "d")
        self.file(self.jobs_root / inner / "live.jsonl", SECRET)
        for link in (self.jobs_root / rid, self.jobs_root / inner / "deeper"):      # the folder itself is a link, and one inside it is
            if os.name == "nt":
                import _winapi
                _winapi.CreateJunction(str(outside), str(link))
            else:
                os.symlink(outside, link, target_is_directory=True)
        erase.delete(self.cfg, cid)
        real, tries = shutil.rmtree, []

        def once_held(path, **more):                      # (so that the second try, which makes files writable, is gone through too)
            tries.append(path)
            if len(tries) == 1:
                raise PermissionError("in use")
            return real(path, **more)
        with mock.patch.object(erase.shutil, "rmtree", once_held), mock.patch.object(erase.os, "chmod", side_effect=os.chmod) as made_writable:
            erase.now(self.cfg, [cid])
        self.assertTrue(precious.exists())
        self.assertFalse([call for call in made_writable.call_args_list if "precious" in str(call) or "deeper" in str(call)])
        self.assertFalse((self.jobs_root / inner).exists())

    def test_the_bin_takes_only_what_lies_in_its_folder(self):
        outside = Path(tempfile.mkdtemp(prefix="jcc-test-outside-"))
        self.addCleanup(shutil.rmtree, outside, True)
        precious = self.file(outside / "precious.txt", "mine")
        self.state.mkdir(parents=True, exist_ok=True)
        bin_ = erase._Bin()
        bin_.take(self.state / ".." / outside.name / "precious.txt", self.state)
        bin_.take(precious, self.state)
        bin_.take(self.state, self.state)
        self.assertTrue(precious.exists() and self.state.exists())


class TestStaysGone(EraseCase):
    def test_an_import_does_not_bring_it_back(self):
        export = json.dumps([{"uuid": "one", "name": "Cakes", "chat_messages": [{"sender": "human", "text": SECRET}]}]).encode()
        history.import_data(self.cfg, export, "export.json")
        cid = history.mirror_id("Claude", "one")
        self.assertTrue(self.chats.get(cid))
        erase.delete(self.cfg, cid)
        erase.now(self.cfg, [cid])
        self.assertEqual(self.left(), [])
        history.import_data(self.cfg, export + b"\n", "export.json")
        history.mirror_chat(self.cfg, "Claude", "one", SECRET, [{"role": "user", "content": SECRET}], "")
        got = history.capture(self.cfg, {"source": "Claude", "url": "https://claude.ai/chat/one", "messages": [{"role": "user", "content": SECRET}]})
        self.assertFalse(got["saved"])
        self.assertEqual(self.left(), [])

    def test_notes_brought_in_from_another_folder_leave_it_out(self):
        cid = self.chat()
        self.say(cid, SECRET, SECRET)
        raw = f"Conversations/Imported/Claude/{hashlib.sha256(b'Claudeone').hexdigest()[:24]}.md"
        self.file(self.vault / raw, SECRET)
        history.mirror_chat(self.cfg, "Claude", "one", SECRET, [{"role": "user", "content": SECRET}], raw)
        other = Path(tempfile.mkdtemp(prefix="jcc-test-vault-"))
        self.addCleanup(shutil.rmtree, other, True)
        shutil.copytree(self.vault, other / "Notes")
        self.file(other / "Notes" / ".obsidian" / "app.json", "{}")
        self.file(other / "Notes" / "Garden.md", "roses")
        for one in (cid, history.mirror_id("Claude", "one")):
            erase.delete(self.cfg, one)
            erase.now(self.cfg, [one])
        here = vaults.own(self.cfg)
        self.addCleanup(shutil.rmtree, here, True)
        vaults.bring(self.cfg, other / "Notes", False, {}, threading.Event())
        brought = [path for path in here.rglob("*") if path.is_file()]
        self.assertIn(here / "Garden.md", brought)
        self.assertEqual([path.name for path in brought if SECRET.encode() in path.read_bytes()], [])

    def test_the_memory_server_is_told_and_told_again_when_it_was_away(self):
        self.state.mkdir(parents=True, exist_ok=True)
        cid, asked, answers = self.chat(), [], [OSError("away"), None]

        def request(endpoint, key, method, path, body=None, **_):
            asked.append((method, path, body))
            if method == "DELETE" and answers.pop(0):
                raise ValueError("Could not reach the Hindsight server.")
            return {}
        current = {"enabled": True, "endpoint": "http://127.0.0.1:1", "bank": "b", "save_chats": True, "recall": True}
        with mock.patch.object(hindsight, "_request", request), mock.patch.object(hindsight, "settings", lambda cfg: current), \
             mock.patch.object(hindsight, "connected", lambda cfg: True), mock.patch.object(hindsight, "_tell_again", 0.0):
            hindsight._send(self.cfg, SECRET, "talk", [], chat=cid)
            ident = asked[0][2]["items"][0]["document_id"]
            self.assertIn(cid, ident)
            erase.delete(self.cfg, cid)
            erase.now(self.cfg, [cid])
            self.assertEqual(hindsight.send_forgets(self.cfg, clock=lambda: 1.0), 1)
            self.assertEqual(hindsight.send_forgets(self.cfg, clock=lambda: 2.0), 1, "not again at once")
            self.assertEqual(hindsight.send_forgets(self.cfg, clock=lambda: 700.0), 0)
            self.assertEqual([a[:2] for a in asked[1:]], [("DELETE", "/v1/default/banks/b/documents/" + ident)] * 2)
            hindsight._send(self.cfg, SECRET, "talk", [], chat=cid)
            self.assertEqual(len(asked), 3, "an exchange still waiting to be saved is not sent any more")


class TestWhatWasMadeInIt(EraseCase):
    """Reminders, timers and quick notes stay when their chat goes, unless its owner says that they go too."""

    def made(self, cid, word=SECRET):
        clock = Reminders(self.cfg)
        clock.add(word + " call", time.time() + 90_000, "reminder", False, cid)
        clock.add(word + " tea", time.time() + 90_000, "timer", True, cid)
        memory.add_note(self.cfg, word + " open", False, cid)
        memory.add_note(self.cfg, word + " kept", True, cid)
        return clock

    def test_what_is_remembered_on_this_computer_only_goes_with_its_chat(self):
        cid, other = self.chat(), self.chat("Holiday")
        memory.remember(self.cfg, f"The {SECRET} is private", cid, kept=True)
        memory.remember(self.cfg, "The sea is private", other, kept=True)
        erase.delete(self.cfg, cid)
        erase.now(self.cfg, [cid])
        self.assertEqual(memory.facts(self.cfg, kept=True), ["The sea is private"])
        self.assertEqual(self.left(), [])

    def test_they_stay_and_lose_the_number_of_the_chat(self):
        cid = self.chat("Plans")
        clock = self.made(cid, "dentist")
        self.assertEqual(erase.made_in(self.cfg, cid), {"reminders": 1, "timers": 1, "notes": 2})
        erase.delete(self.cfg, cid)
        self.assertEqual(len(clock.listing()), 2, "they still ring while the chat can be brought back")
        erase.now(self.cfg, [cid])
        self.assertEqual([("chat" in r, "held" in r) for r in clock.listing()], [(False, False)] * 2)
        self.assertIn("dentist open", self.notes.read(memory.NOTES_NOTE)); self.assertIn("dentist kept", self.notes.read(memory.KEPT_NOTES))
        self.assertNotIn(cid, (self.state / memory.NOTE_ORIGINS).read_text("utf-8"))

    def test_with_one_choice_they_go_too_and_come_back_with_the_chat(self):
        cid, other = self.chat(), self.chat("Holiday")
        clock = self.made(cid)
        self.made(other, "seaside")
        erase.delete(self.cfg, cid, also=True)
        self.assertEqual(sorted(r["text"] for r in clock.listing()), ["seaside call", "seaside tea"])
        self.assertEqual(clock.cancel(), 2, "what cannot be seen is not counted either")
        erase.restore(self.cfg, cid)
        self.assertEqual(sorted(r["text"] for r in clock.listing()), [SECRET + " call", SECRET + " tea"])
        erase.delete(self.cfg, cid, also=True)
        with mock.patch("jcc.reminders.time.time", lambda now=time.time() + 100_000: now):
            self.assertEqual(clock.due_now(), [], "one of a deleted chat does not ring")
        self.assertEqual(erase.sweep(self.cfg, clock=lambda: time.time() + erase.UNDO + 5)["erased"], 1)
        self.assertEqual(clock.of_chats([cid]), [])
        self.assertEqual(self.left(), [])
        self.assertIn("seaside open", self.notes.read(memory.NOTES_NOTE)); self.assertIn("seaside kept", self.notes.read(memory.KEPT_NOTES))

    def test_brought_back_late_a_timer_stays_quiet_and_a_reminder_is_still_told(self):
        cid = self.chat("Plans")
        clock = self.made(cid, "dentist")
        erase.delete(self.cfg, cid, also=True)
        with mock.patch("jcc.reminders.time.time", lambda now=time.time() + 100_000: now):
            erase.restore(self.cfg, cid)
            self.assertEqual([r["text"] for r in clock.due_now()], ["dentist call"])

    def test_a_note_its_owner_changed_since_is_theirs(self):
        cid = self.chat("Plans")
        memory.add_note(self.cfg, "buy milk", False, cid)
        self.notes.write(memory.NOTES_NOTE, self.notes.read(memory.NOTES_NOTE).replace("buy milk", "buy oat milk"))
        self.assertEqual(erase.made_in(self.cfg, cid)["notes"], 0)
        erase.delete(self.cfg, cid, also=True); erase.now(self.cfg, [cid])
        self.assertIn("buy oat milk", self.notes.read(memory.NOTES_NOTE))

    def test_the_records_of_an_added_account_go_too(self):
        cid = self.chat()
        place = self.jobs_root / "chat-sessions" / cid
        name = re.sub(r"[^A-Za-z0-9]", "-", str(place))
        mine = self.file(self.state / "ai-accounts" / "claude" / "0a1b2c3d" / "projects" / name / "s.jsonl", json.dumps({"cwd": str(place), "text": SECRET}) + "\n")
        signed = self.file(self.state / "ai-accounts" / "claude" / "0a1b2c3d" / ".credentials.json", "{}")
        erase.delete(self.cfg, cid); erase.now(self.cfg, [cid])
        self.assertFalse(mine.exists()); self.assertTrue(signed.exists())


class TestMadeWithoutAnAI(AssistantCase):
    def test_what_jarvis_did_by_itself_is_known_by_its_chat_also_a_new_one(self):
        agent = assistant.Assistant(self.cfg, 1234, lambda argv, **kw: FakeClaude([]), exe="claude", act=lambda *a: None)
        self.agents.append(agent)
        cid = agent.say("make a note that the paint is blue")["chat"]
        agent.say("set a timer for ten minutes", cid)
        agent.say("remind me to water the plants in two hours", cid)
        self.assertEqual(erase.made_in(self.cfg, cid), {"reminders": 1, "timers": 1, "notes": 1})


class TestARealConversation(GuiTestCase):
    """Nothing is put in place by hand here: JARVIS itself writes down what it writes down."""

    def left(self):
        return [p.relative_to(self.tmp).as_posix() for p in self.tmp.rglob("*") if p.is_file() and SECRET.encode() in p.read_bytes().lower()]

    def wait(self, true):
        until = time.time() + 8
        while not true() and time.time() < until:
            time.sleep(0.03)
        self.assertTrue(true())

    def test_what_was_really_said_done_and_remembered_goes(self):
        cfg, saved = self.state.cfg, []
        # (The stand-in has a made-up process number: the real close would end whatever program has it.)
        ending = mock.patch.object(assistant.Session, "close", lambda session: session.proc.close())
        ending.start()
        self.addCleanup(ending.stop)
        agent = assistant.Assistant(cfg, 1234, lambda argv, **kw: FakeClaude([[("text", f"A {SECRET} is round.")], [("text", f"I know about the {SECRET}.")]]),
                                    exe="claude", act=lambda kind, value=None: None)
        agent.apps.refresh_soon = lambda: None
        self.addCleanup(agent.close)
        self.addCleanup(setattr, self.state, "assistant", self.state.assistant)
        self.state.assistant = agent
        assistant.configure(cfg, {"pc_control": False})
        with mock.patch.object(hindsight, "save_exchange", lambda *a, **k: saved.append(k.get("chat"))):
            chat = agent.say(f"remember that my {SECRET} is in the attic", None)["chat"]             # done at once, with no AI
            self.assertEqual(len(memory.facts(cfg)), 1)
            for text in (f"what shape is a {SECRET}", "and what do you know"):
                turn = agent.say(text, chat, model="haiku")
                self.wait(lambda: chat not in agent.turns)
            self.wait(lambda: len(saved) == 2)
        self.assertEqual(saved, [chat, chat])
        # the AI remembers something by itself, through the same door as always
        turn = assistant.Turn(turn["id"], chat, "haiku", False, None)
        turn.session = mock.Mock(id="s1")
        agent.turns[chat], agent.session_chat["s1"] = turn, chat
        gate = self.state.voice_tool({"op": "gate", "session": "s1", "tool": "remember", "args": {"fact": f"The {SECRET} is blue"}})
        self.assertTrue(gate["ok"], gate)
        self.state.voice_tool({"op": "do", "session": "s1", "permit": gate["permit"]})
        del agent.turns[chat]
        self.assertEqual(len(memory.facts(cfg)), 2)
        # what the microphone heard: not word for word what was sent, and a line said later, in no chat
        log = decide.DecisionLog(cfg)
        log.record("addressed", f"hey jarvis uh what is a {SECRET}", agent._context(chat, False, True), "filter", None, "send", {})
        with mock.patch("jcc.decide.time.time", lambda real=time.time: real() + 7200):
            log.record("addressed", "is dinner ready", agent._context(chat, False, True), "filter", None, "drop", {})
            # said over JARVIS while it worked on this chat's request: the row says what it was working on
            log.record("addressed", "close the door", {"jarvis_was": "working", "task": f"what shape is a {SECRET}"}, "filter", None, "resume", {})
        agent.improver.settle()
        self.assertTrue(self.left())

        erase.delete(cfg, chat, agent)
        self.assertEqual(erase.now(cfg, [chat], agent)["erased"], 1)
        agent.improver.settle()
        self.assertEqual(memory.facts(cfg), [])
        self.assertEqual(self.left(), [])
        for line in ("is dinner ready", "close the door"):
            self.assertIn(line, log.path.read_text("utf-8"), "what belongs to no chat stays, without the words of this one")
        held = [agent.last_said, agent.sessions, agent.marks, agent.asked_back, agent.waiting, agent.improver.last, agent.improver.pending]
        self.assertNotIn(SECRET, repr(held).lower())
        self.assertNotIn(chat, repr(held))


class TestWhileItAnswers(AssistantCase):
    def left(self, word):
        return [p.name for root in (self.vault, self.state, self.jobs_root) for p in root.rglob("*") if p.is_file() and word.encode() in p.read_bytes().lower()]

    def test_an_answer_that_is_going_on_is_stopped_first(self):
        agent = self.make([[("text", SECRET + " and more"), ("hang", None)]])
        chat = agent.say("tell me about " + SECRET, None, model="haiku")["chat"]
        until = time.time() + 5
        while not self.procs[-1:] or not self.procs[0].sent and time.time() < until:
            time.sleep(0.02)
        erase.delete(self.cfg, chat, agent)
        self.assertNotIn(chat, agent.turns)
        self.assertEqual(erase.now(self.cfg, [chat], agent)["erased"], 1)
        time.sleep(0.5)
        self.assertEqual(self.left(SECRET), [])
        self.assertFalse({chat} & (set(agent.sessions) | set(agent.last_said) | set(agent.unsaved)))

    def test_one_that_does_not_end_is_waited_for(self):
        agent = self.make([[("text", "Hello.")]])
        chat = agent.say("hello", None, model="haiku")["chat"]
        self.finish(agent)
        erase.delete(self.cfg, chat, agent)
        agent.turns[chat] = assistant.Turn("20260101-000000-aaaa", chat, "haiku", False, None)
        with mock.patch.object(agent, "stop"), mock.patch.object(assistant.Assistant, "LEAVE", 0.2):
            got = erase.now(self.cfg, [chat], agent)
        self.assertEqual((got["erased"], got["waiting"]), (0, 1))
        self.assertTrue((self.vault / f"Conversations/{chat}.md").exists(), "nothing is taken while something may still be written")
        del agent.turns[chat]
        self.assertEqual(erase.now(self.cfg, [chat], agent)["erased"], 1)

    def test_an_answer_still_waiting_to_be_saved_is_let_go(self):
        agent = self.make([[("text", "Hello.")]])
        chat = agent.say("hello", None, model="haiku")["chat"]
        self.finish(agent)
        real, held = Chats.update, [True]

        def update(chats, cid, **what):
            if held[0]:
                raise PermissionError("in use")
            return real(chats, cid, **what)
        with mock.patch.object(Chats, "update", update):
            agent._keep(chat, {"role": "assistant", "content": SECRET, "receipt": "20260101-000000-aaaa", "status": "done"})
            erase.delete(self.cfg, chat, agent)
            self.assertEqual(erase.now(self.cfg, [chat], agent)["erased"], 1)
            held[0] = False
            until = time.monotonic() + 30
            while agent.unsaved and time.monotonic() < until:
                time.sleep(0.05)
        self.assertEqual(agent.unsaved, {})
        self.assertEqual(self.left(SECRET), [])


if __name__ == "__main__":
    unittest.main()
