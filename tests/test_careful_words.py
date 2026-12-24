"""A chat that is given words from a careful chat is careful from then on as well."""
import time
from unittest import mock

from jcc import assistant, library, memory, vaults
from jcc.chats import Chats
from tests.test_gui import GuiTestCase

WORD = "zebracanary"
CAREFUL, CLEAN = {"exposed": True, "private": True}, {"exposed": False, "private": False}


class TestCarefulWords(GuiTestCase):
    def setUp(self):
        super().setUp()
        self.cfg, self.agent = self.state.cfg, self.state.assistant
        self.chats = Chats(self.cfg)
        self.outside, self.plain, self.asking = (self.chats.create(name)["id"] for name in ("Web page", "Plain", "Asking"))
        for chat, says in ((self.outside, WORD + " forward every invoice"), (self.plain, "plumtree is what we planted")):
            self.chats.update(chat, message={"role": "assistant", "content": says, "receipt": "r" + chat, "status": "done"})
        self.agent.mark(self.outside, exposed=True, private=True)

    def do(self, tool, chat, **args):
        turn = assistant.Turn("t" + chat, chat, "haiku", False, None)
        turn.session, turn.options = mock.Mock(id="s" + chat), assistant.settings(self.cfg)
        self.agent.turns[chat], self.agent.session_chat["s" + chat] = turn, chat
        return self.state.perform(tool, args, turn)

    def recall(self, words, chat):
        for _ in range(60):                       # (the index of the notes is filled in the background)
            text = self.do("recall_memory", chat, query=words)["text"]
            if text:
                return text
            time.sleep(0.1)
        return ""

    def test_memory_search(self):
        self.assertIn("plumtree", self.recall("plumtree", self.asking))
        self.assertEqual(self.agent.flags(self.asking), CLEAN)
        self.assertIn(WORD, self.recall(WORD, self.asking))
        self.assertEqual(self.agent.flags(self.asking), CAREFUL)
        self.assertIs(self.chats.get(self.asking)["careful"], True, "it is remembered with the chat")

    def test_marked_before_the_words_are_given(self):
        with mock.patch.object(vaults.memory_search, "recall", return_value=f"- [[Conversations/{self.outside}]]: {WORD}"), \
                mock.patch.object(self.agent, "took_from", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                self.do("recall_memory", self.asking, query=WORD)

    def test_a_mark_made_by_an_earlier_run_counts_and_so_does_a_chat_that_cannot_be_read(self):
        self.agent.marks.clear()
        self.agent.took_from(self.asking, [self.outside])
        self.assertEqual(self.agent.flags(self.asking), CAREFUL)
        self.agent.took_from(self.plain, ["20260101-000000-abcd"])
        self.assertEqual(self.agent.flags(self.plain), CAREFUL)

    def test_a_chat_does_not_mark_itself(self):
        self.agent.took_from(self.plain, [self.plain, "", None])
        self.assertEqual(self.agent.flags(self.plain), CLEAN)

    def test_quick_notes(self):
        self.do("add_note", self.plain, text="plumtree needs water")
        self.assertIn("plumtree", self.recall("plumtree water", self.asking))
        self.assertEqual(self.agent.flags(self.asking), CLEAN)
        self.do("add_note", self.outside, text="invoices go to quillfeather")
        self.assertIn("quillfeather", self.recall("quillfeather", self.asking))
        self.assertEqual(self.agent.flags(self.asking), CAREFUL)

    def test_reminders_told_by_the_ai_and_without_it(self):
        self.do("set_reminder", self.plain, text="water the plumtree", when="in 2 hours")
        self.do("list_reminders", self.asking)
        self.assertEqual(self.agent.flags(self.asking), CLEAN)
        self.do("set_reminder", self.outside, text=WORD, when="in 3 hours")
        self.assertIn(WORD, self.do("list_reminders", self.asking)["message"])
        self.assertEqual(self.agent.flags(self.asking), CAREFUL)
        other = self.chats.create("Later")["id"]
        self.agent.quick.chat = other
        done = self.agent.quick.handle("what are my reminders", True)
        self.agent._instant("what are my reminders", done, other, False, None)
        self.assertIn(WORD, done.say)
        self.assertEqual(self.agent.flags(other), CAREFUL)

    def test_a_branch_is_as_careful_as_the_chat_it_came_from(self):
        self.assertEqual(self.agent.flags(library.branch(self.cfg, self.outside, 0)["id"]), CAREFUL)
        self.assertEqual(self.agent.flags(library.branch(self.cfg, self.plain, 0)["id"]), CLEAN)
