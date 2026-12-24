"""What JARVIS saves from a chat that used a note that stays on this computer stays here as well."""
import json
import threading
import time
from unittest import mock

from jcc import assistant, erase, hindsight, memory, phone_link, privacy, quick
from jcc.chats import Chats
from jcc.vault import header, parse_frontmatter
from jcc.voice_tools import Toolbox
from tests.test_gui import GuiTestCase
from tests.test_phone_link import ME

WORD = "zebrasecret"


class TestSavedFromAKeptChat(GuiTestCase):
    def setUp(self):
        super().setUp()
        self.cfg, self.agent = self.state.cfg, self.state.assistant
        phone_link._change(self.cfg, ME, name="iPhone", added=1, level="computer", keys=[], removed=False)
        self.hub = phone_link.Hub(self.cfg, self.agent, laptop="c" * 64)
        self.chats = Chats(self.cfg)
        self.kept, self.plain = (self.chats.create(name)["id"] for name in ("Shed", "Plain"))
        self.chats.update(self.kept, message={"role": "assistant", "content": "It is " + WORD, "receipt": "r1", "status": "done"}, kept_from="r1")

    def turn(self, chat, phone=""):
        turn = assistant.Turn("t" + chat, chat, "haiku", False, None)
        turn.session, turn.phone, turn.options = mock.Mock(id="s" + chat), phone, assistant.settings(self.cfg)
        self.agent.turns[chat], self.agent.session_chat["s" + chat] = turn, chat
        return turn

    def do(self, tool, chat, phone="", **args):
        return self.state.perform(tool, args, self.turn(chat, phone))["message"]

    def asked(self, op, **fields):
        return json.dumps(list(self.hub.serve(ME, {"op": op, **fields}, [], threading.Event())), default=str)

    def quick(self, text, chat):
        self.agent.quick.chat = chat
        done = self.agent.quick.handle(text, True)
        return self.agent._instant(text, done, chat, False, None), done

    def nothing_reaches_a_phone(self):
        new = self.chats.create("From the phone")["id"]
        for what in (self.asked("facts"), self.asked("notes", find=WORD), self.asked("notes", query=WORD), self.asked("note", path=memory.NOTES_NOTE),
                     self.asked("note", path=memory.KEPT_NOTES), self.asked("note", path=memory.KEPT_MEMORY), self.do("list_reminders", new, ME),
                     json.dumps(self.state.perform("recall_memory", {"query": "shed " + WORD}, self.turn(new, ME))), memory.prompt_block(self.cfg)):
            self.assertNotIn(WORD, what)

    def test_the_tools(self):
        with mock.patch.object(hindsight, "retain") as sent:
            for tool, args in (("remember", {"fact": "The shed code is " + WORD}), ("add_note", {"text": "Shed code " + WORD}),
                               ("set_reminder", {"text": "use " + WORD, "when": "in 2 hours"})):
                self.assertIn("this computer only", self.do(tool, self.kept, **args))
            self.do("set_timer", self.kept, duration="10 minutes", label=WORD)
            sent.assert_not_called()
            self.do("remember", self.plain, fact="Likes tea")
            sent.assert_called_once()
        self.nothing_reaches_a_phone()
        self.assertIn("Likes tea", self.asked("facts"))
        for rel in (memory.KEPT_MEMORY, memory.KEPT_NOTES):
            self.assertTrue(privacy.stays_here(header(self.cfg.vault / rel)))

    def test_said_in_plain_words_with_no_ai(self):
        for text in (f"remember that the shed code is {WORD}", f"make a note that the shed code is {WORD}", f"remind me to use {WORD} in 2 hours",
                     f"set a timer for 10 minutes called {WORD}"):
            self.quick(text, self.kept)
        self.assertEqual(4, len(memory.facts(self.cfg, True)) + (self.cfg.vault / memory.KEPT_NOTES).is_file() + len(self.agent.reminders.listing()))
        self.nothing_reaches_a_phone()

    def test_the_header_comes_back_when_it_was_taken_out(self):
        self.do("remember", self.kept, fact="one " + WORD)
        path = self.cfg.vault / memory.KEPT_MEMORY
        path.write_text("- one " + WORD + "\n", "utf-8")
        self.do("remember", self.kept, fact="two " + WORD)
        self.assertTrue(privacy.stays_here(header(path)))
        self.assertEqual(2, len(memory.facts(self.cfg, True)))

    def test_forgetting_works_on_both_lists_but_not_from_a_phone(self):
        self.do("remember", self.kept, fact="Shed " + WORD)
        self.do("remember", self.plain, fact="Shed is green")
        self.assertIn("Forgot 1 ", self.do("forget", self.plain, ME, words="shed"))
        self.assertIn("Nothing", self.do("forget", self.plain, ME, words=WORD))
        self.do("remember", self.plain, fact="Shed is green")
        self.assertIn("Forgot 2 ", self.do("forget", self.plain, words="shed"))

    def test_a_fact_is_in_one_list(self):
        self.do("remember", self.kept, fact="Shed is green")
        self.do("remember", self.plain, fact="shed is green")
        self.assertEqual((["shed is green"], []), (memory.facts(self.cfg), memory.facts(self.cfg, True)))
        self.do("remember", self.kept, fact="Shed is green")
        self.assertEqual([], memory.facts(self.cfg, True))

    def test_it_goes_when_its_chat_is_deleted_for_good(self):
        self.do("remember", self.kept, fact="Shed " + WORD)
        self.do("remember", self.plain, fact="Likes tea")
        self.quick("remember that the gate code is " + WORD, self.kept)
        other = self.chats.create("Other")["id"]
        self.chats.update(other, message={"role": "assistant", "content": "x", "receipt": "r2", "status": "done"}, kept_from="r2")
        self.do("remember", other, fact="Keep this one")
        self.agent.turns.clear()
        erase.delete(self.cfg, self.kept)
        self.assertEqual(1, erase.now(self.cfg, [self.kept])["erased"])
        self.assertEqual((["Likes tea"], ["Keep this one"]), (memory.facts(self.cfg), memory.facts(self.cfg, True)))
        self.assertEqual([self.kept], next(iter(self.hub.serve(ME, {"op": "gone", "ids": [self.kept, self.plain]}, [], threading.Event())))["gone"])

    def test_a_phone_does_not_cancel_what_it_cannot_see(self):
        self.do("set_reminder", self.kept, text="use " + WORD, when="in 2 hours")
        self.do("set_reminder", self.plain, text="feed the cat", when="in 2 hours")
        self.assertIn("Nothing", self.do("cancel_reminder", self.plain, ME, text=WORD))
        self.assertIn("Cancelled 1.", self.do("cancel_reminder", self.plain, ME))
        self.assertEqual(1, len(self.agent.reminders.listing()))
        self.assertIn("Cancelled 1.", self.do("cancel_reminder", self.plain))

    def test_told_again_at_the_computer_it_marks_that_chat(self):
        self.do("set_reminder", self.kept, text="use " + WORD, when="in 2 hours")
        self.do("remember", self.kept, fact="The shed code is " + WORD)
        listed, short, looked = (self.chats.create("Later")["id"] for _ in range(3))
        self.assertIn(WORD, self.do("list_reminders", listed))
        self.assertIn(WORD, self.quick("what are my reminders", short)[1].say)
        self.assertIn(WORD, self.state.perform("recall_memory", {"query": "shed code"}, self.turn(looked))["text"])
        for chat in (listed, short, looked):
            self.assertTrue(self.agent.kept_from(chat))
            self.assertNotIn(WORD, self.asked("chat", id=chat))
        self.assertIn(memory.MORE, memory.prompt_block(self.cfg))

    def write(self, chat, path, content):
        turn = self.turn(chat)

        def service(op, body):
            got = []
            worker = threading.Thread(target=lambda: got.append(self.agent.gate(turn.session.id, body["tool"], body["args"])), daemon=True)
            worker.start()
            end = time.time() + 20
            while worker.is_alive() and time.time() < end:
                worker.join(0.02)
                for ident in list(self.agent.pending):
                    self.agent.decide(ident, True)
            return got[0]
        tools = Toolbox(service=service)
        return tools.write_file(str(path), content)

    def test_a_written_file(self):
        new, old, text = (self.cfg.vault / "Notes" / name for name in ("new.md", "old.md", "plain.txt"))
        self.write(self.plain, old, "# Old\n")
        self.assertIn("# Old", self.asked("note", path="Notes/old.md"))
        self.assertNotIn("this computer", self.write(self.plain, old, "# Old again\n"))
        self.assertIn("stays on this computer only", self.write(self.kept, new, f"---\ntitle: x\ncloud_sync: true\n---\n{WORD}"))
        self.assertIn("from now on", self.write(self.kept, old, WORD))
        for path in (new, old):
            self.assertTrue(privacy.stays_here(header(path)))
            self.assertNotIn(WORD, self.asked("note", path="Notes/" + path.name))
        self.assertEqual("x", header(new)["title"])
        self.assertIn("cannot be marked", self.write(self.kept, text, WORD))


class TestTheHeader(GuiTestCase):
    def test_whatever_was_there(self):
        for text in ("", "words", "---\n\nwords", "---\ntitle: a\n---\nwords", "---\r\nCloud_Sync: true\r\ntitle: a\r\n---\r\nwords", "\ufeff---\n'cloud_sync': yes\n---\nwords",
                     "---\nnever closed\nwords", "---\n---\nwords", "---\ntags:\n  - a\nprivate: true\n---\nwords"):
            with self.subTest(text=text):
                made = privacy.keep_here(text)
                self.assertTrue(privacy.stays_here(parse_frontmatter(made)[0]))
                self.assertEqual("words" in text, "words" in made)
                self.assertEqual("private: true" in text, privacy.withheld(parse_frontmatter(made)[0]))
                self.assertEqual(made, privacy.keep_here(made))
