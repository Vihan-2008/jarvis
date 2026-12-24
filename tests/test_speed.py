"""What is asked for again and again must not redo work that has not changed."""
import http.client
import json
import os
import sqlite3
import time
from unittest import mock

from jcc import activity, efficiency, memory_search, receipts, vault
from jcc.config import load
from jcc.usage import Usage
from jcc.vault import render_note
from tests.helpers import EngineTestCase
from tests.test_gui import GuiTestCase


def aged(path, text, seconds=60):
    """A file written a while ago (one written this moment is deliberately read again)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, "utf-8")
    then = time.time() - seconds
    os.utime(path, (then, then))


class KeptFiles(EngineTestCase):
    def test_an_unchanged_note_is_read_once_and_a_changed_one_again(self):
        note = self.vault / "Jobs" / "a.md"
        aged(note, render_note({"id": "a", "status": "running"}, "x"))
        with mock.patch.object(vault, "parse_frontmatter", wraps=vault.parse_frontmatter) as parse:
            first = vault.header(note)
            first["status"] = "changed by the caller"
            self.assertEqual(vault.header(note)["status"], "running")
            self.assertEqual(parse.call_count, 1)
            aged(note, render_note({"id": "a", "status": "stopped"}, "x"), seconds=30)      # the same length
            self.assertEqual(vault.header(note)["status"], "stopped")

    def test_a_note_written_this_moment_is_not_kept(self):
        note = self.vault / "b.md"
        note.write_text(render_note({"n": 1}, ""), "utf-8")
        vault.header(note)
        stamp = note.stat().st_mtime_ns
        note.write_text(render_note({"n": 2}, ""), "utf-8")
        os.utime(note, ns=(stamp, stamp))                       # the clock had not moved on, and the length is the same
        self.assertEqual(vault.header(note)["n"], 2)

    def test_lists_leave_out_a_damaged_file_and_follow_a_repaired_one(self):
        cfg = load()
        aged(cfg.jobs_root / "one" / "metrics.json", json.dumps({"id": "one", "updated_at": 1}))
        aged(cfg.jobs_root / "two" / "metrics.json", "{half")
        aged(cfg.jobs_root / "one" / "alert.json", json.dumps({"id": "one", "at": 1}))
        self.assertEqual([r["id"] for r in efficiency.summary(cfg)], ["one"])
        self.assertEqual([r["id"] for r in activity.alerts(cfg)], ["one"])
        aged(cfg.jobs_root / "two" / "metrics.json", json.dumps({"id": "two", "updated_at": 2}), seconds=30)
        (cfg.jobs_root / "one" / "metrics.json").unlink()
        self.assertEqual([r["id"] for r in efficiency.summary(cfg)], ["two"])

    def test_recent_requests_read_each_note_once(self):
        for i in range(5):
            aged(self.vault / "Requests" / f"r{i}.md", render_note({"id": f"r{i}"}, "x"))
        kept = receipts.Vault(self.vault)
        self.assertEqual(len(receipts.recent(kept)), 5)
        with mock.patch.object(vault, "parse_frontmatter", side_effect=AssertionError("read again")):
            self.assertEqual([r["id"] for r in receipts.recent(kept)], ["r4", "r3", "r2", "r1", "r0"])


class MemoryIndex(EngineTestCase):
    def deletes(self, run):
        """How many times a search reads the whole index to delete from it (a delete by number reads only that note's part)."""
        seen, real = [], sqlite3.connect

        def connect(*args, **kw):
            db = real(*args, **kw)
            db.set_trace_callback(seen.append)
            return db
        with mock.patch.object(memory_search.sqlite3, "connect", connect):
            found = run()
        return found, sum(s.startswith("delete from passages") and "rowid between" not in s for s in seen)

    def test_changed_notes_are_replaced_without_reading_the_whole_index(self):
        cfg = load()
        for i in range(8):
            aged(self.vault / "Projects" / f"n{i}.md", f"walrus number{i}")
        search = lambda words: self.deletes(lambda: [rel for rel, _ in memory_search.search(cfg, words)])      # noqa: E731
        self.assertEqual(search("number3"), (["Projects/n3.md"], 0))                # nothing to clean the first time
        for i in range(6):
            aged(self.vault / "Projects" / f"n{i}.md", f"walrus changed{i}", seconds=30)
        (self.vault / "Projects" / "n7.md").unlink()
        self.assertEqual(search("changed3"), (["Projects/n3.md"], 0))
        self.assertEqual(search("number3"), ([], 0))                               # the old words are gone
        self.assertEqual(search("number7"), ([], 0))                               # and the deleted note
        self.assertEqual(search("number6"), (["Projects/n6.md"], 0))

    def test_a_note_made_private_leaves_the_index(self):
        cfg = load()
        aged(self.vault / "Projects" / "n.md", "walrus")
        self.assertEqual(len(memory_search.search(cfg, "walrus")), 1)
        aged(self.vault / "Projects" / "n.md", "---\nprivate: true\n---\nwalrus", seconds=30)
        self.assertEqual(memory_search.search(cfg, "walrus"), [])
        db = sqlite3.connect(cfg.state_dir / memory_search.FILE)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("select count(*) from passages").fetchone(), (0,))


class UsageIndexes(EngineTestCase):
    def test_the_growing_tables_are_not_read_whole(self):
        cfg = load()
        u = Usage(cfg.state_dir, cfg.caps)
        self.addCleanup(u.close)
        for query in ("select agent, count(*) from agent_runs where day='x' group by agent", "select day from turns where ts > 1"):
            plan = " ".join(row[3] for row in u.db.execute("explain query plan " + query))
            self.assertIn("USING", plan)
            self.assertNotIn("SCAN", plan)


class OwnFiles(GuiTestCase):
    def ask(self, path, tag=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(c.close)
        c.request("GET", path, headers={"Host": f"127.0.0.1:{self.port}", **({"If-None-Match": tag} if tag else {})})
        r = c.getresponse()
        return r, r.read()

    def test_the_window_keeps_its_scripts_but_always_asks_if_they_changed(self):
        first, body = self.ask("/nova.js")
        self.assertEqual((first.status, first.getheader("Cache-Control")), (200, "no-cache"))
        self.assertTrue(body)
        again, nothing = self.ask("/nova.js", first.getheader("ETag"))
        self.assertEqual((again.status, nothing), (304, b""))
        self.assertEqual(again.getheader("Content-Security-Policy"), first.getheader("Content-Security-Policy"))
        other, whole = self.ask("/nova.js", '"an older version"')
        self.assertEqual((other.status, whole), (200, body))

    def test_the_page_and_answers_are_never_kept(self):
        for path in ("/", "/api/state"):
            r, _ = self.ask(path)
            self.assertEqual(r.getheader("Cache-Control"), "no-store")
            self.assertIsNone(r.getheader("ETag"))
