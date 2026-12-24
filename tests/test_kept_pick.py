"""A chat that holds what stays on this computer: another AI on the internet is told nothing of it before its owner says yes,
also when they picked that AI themselves, or by a slip. (Invented words, stand-in AIs.)"""
import json
import threading
import time
import unittest
from unittest import mock

from jcc import assistant, providers
from tests.test_brain import LIMIT
from tests.test_carry import CarryCase

SECRET = "under the blue flowerpot"
HERE = "groq:openai/gpt-oss-120b"               # (made to count as an AI that runs on this computer)


class TestPickedInAKeptChat(CarryCase):
    def setUp(self):
        super().setUp()
        self.connect()
        here = mock.patch.dict(providers.CATALOG["groq"], {"local": True})
        here.start()
        self.addCleanup(here.stop)

    def chat(self, kept=True):
        agent = self.agent([[("text", "Hello from Claude.")], [("text", "And again.")]], [[("text", "Hello once more.")]])
        self.replies = [[{"text": f"The key is {SECRET}."}], [{"text": "Still here."}]]
        first = agent.say("where is the key", model=HERE)
        self.finish(agent, ident=first["id"])
        if kept:
            agent.used_kept(first["chat"], first["id"])
        self.questions = []
        return agent, first["chat"]

    def answering(self, agent, yes):
        def answer(turn, question, detail="", kind="", **more):
            self.questions.append((question, more))
            self.assertNotIn(SECRET, json.dumps([proc.sent for proc in self.procs]), "asked before anything is sent")
            return yes
        agent.ask_owner = answer

    def ask(self, agent, chat, model="haiku", **more):
        info = agent.say("is it warm today", chat, model=model, **more)
        self.finish(agent, ident=info["id"])
        return self.rows(chat)[-1]

    def sent(self):
        return json.dumps([proc.sent for proc in self.procs])

    def test_no_means_nothing_at_all_is_sent_and_it_is_asked_again_next_time(self):
        agent, chat = self.chat()
        self.answering(agent, False)
        for times in (1, 2):
            row = self.ask(agent, chat)
            self.assertIn("Nothing was sent to Claude", row[1])
            self.assertEqual(len(self.questions), times)
        self.assertNotIn(SECRET, self.sent())
        self.assertNotIn("is it warm today", self.sent())
        self.assertEqual(self.ask(agent, chat, HERE)[1], "Still here.", "the AI on this computer goes on there without a question")
        self.assertEqual(len(self.questions), 2)

    def test_the_ai_that_was_told_nothing_is_the_one_named(self):
        agent, chat = self.chat()
        providers._save(self.cfg, {**providers.settings(self.cfg), "cerebras": {}})
        self.answering(agent, False)
        self.replies = [[{"text": "It must not be asked."}]]
        self.assertIn("Nothing was sent to Cerebras", self.ask(agent, chat, "cerebras:test-model")[1])
        self.assertEqual(assistant.Chats(self.cfg).get(chat)["messages"][-1]["agent"], "cerebras")
        self.assertNotIn("switched", assistant.Chats(self.cfg).get(chat)["messages"][-1])
        self.assertEqual(len(self.replies), 1)

    def test_yes_is_asked_once_for_that_ai_and_chat(self):
        agent, chat = self.chat()
        self.answering(agent, True)
        self.assertEqual(self.ask(agent, chat)[1], "Hello from Claude.")
        self.assertIn(SECRET, self.sent())
        self.ask(agent, chat)
        self.assertEqual(len(self.questions), 1)
        question, more = self.questions[0]
        self.assertIn("Send it to Claude?", question)
        self.assertIs(more["phone_ok"], False, "only at the computer can this be allowed")
        self.assertEqual(more["labels"]["why"], "If you do not answer, nothing is sent.")

    def test_no_answer_to_the_real_question_sends_nothing(self):
        agent, chat = self.chat()
        real = agent.ask_owner
        agent.ask_owner = lambda *a, **k: real(*a, **{**k, "timeout": 0.05})
        for spoken in (False, True):
            self.assertIn("Nothing was sent to Claude", self.ask(agent, chat, spoken=spoken)[1])
        self.assertNotIn(SECRET, self.sent())

    def test_the_question_is_the_one_the_window_and_the_voice_already_answer(self):
        agent, chat = self.chat()
        def yes():
            deadline = time.time() + 5
            while time.time() < deadline and not agent.pending:
                time.sleep(0.01)
            agent.decide(next(iter(agent.pending)), True)
        threading.Thread(target=yes, daemon=True).start()
        self.assertEqual(self.ask(agent, chat, spoken=True)[1], "Hello from Claude.")

    def test_a_request_from_a_phone_is_told_nothing_of_it_so_it_is_not_asked(self):
        agent, chat = self.chat()
        self.answering(agent, True)
        self.assertEqual(self.ask(agent, chat, phone="chat")[1], "Hello from Claude.")
        self.assertEqual(self.questions, [])
        self.assertNotIn(SECRET, self.sent())
        self.answering(agent, False)
        self.assertIn("Nothing was sent", self.ask(agent, chat)[1], "that answer does not count as having been told")

    def test_other_chats_and_the_ai_that_used_the_note_itself_are_not_asked_about(self):
        agent, chat = self.chat(kept=False)
        self.answering(agent, False)
        self.assertEqual(self.ask(agent, chat)[1], "Hello from Claude.")
        agent.used_kept(chat, self.last(chat))
        self.assertEqual(self.ask(agent, chat)[1], "And again.")
        self.assertEqual(self.questions, [])

    def test_a_stand_in_here_that_used_the_note_is_not_taken_for_the_ai_it_stood_in_for(self):
        self.stood_in(False)

    def test_nor_is_one_that_took_over_part_of_the_way_through(self):
        self.stood_in(True)

    def stood_in(self, partway):
        agent = self.agent([[("text", "I will look. "), ("limit", LIMIT)] if partway else [("limit", LIMIT)]], [[("text", "Hello from Claude.")]])
        agent.ask_owner = lambda *a, **k: True            # (at its limit: yes, another may finish it)
        self.replies = [[{"text": f"The key is {SECRET}."}]]
        start = agent.say("where is the key", model="haiku")
        self.finish(agent, ident=start["id"])
        chat = start["chat"]
        self.assertIn(SECRET, self.rows(chat)[-1][1])
        agent.used_kept(chat, start["id"])
        self.back(agent)
        self.questions = []
        self.procs[0].sent.clear()
        self.answering(agent, False)
        self.assertIn("Nothing was sent to Claude", self.ask(agent, chat)[1])
        self.assertEqual(len(self.questions), 1)
        self.assertNotIn(SECRET, self.sent())

    def test_a_reply_from_a_phone_to_the_kept_answer_does_not_carry_its_words(self):
        agent, chat = self.chat()
        rid = agent.kept_from(chat)
        for about in ({"role": "assistant", "receipt": rid}, {"role": "assistant", "receipt": rid, "part": SECRET}):
            try:
                self.ask(agent, chat, phone="chat", reply_to=about)
            except ValueError:
                pass                                       # (refused outright is as good)
            self.assertNotIn(SECRET, self.sent())

    def test_whoever_judges_an_overheard_line_is_told_nothing_that_was_said_in_such_a_chat(self):
        seen = []

        class Judge:
            log = mock.Mock(record=mock.Mock(return_value="d1"))
            backend = staticmethod(lambda: "auto")

            def noul(self, about, *a, **k):
                seen.append(json.dumps(about))
                return 0.1, "haiku"
        agent, chat = self.chat(kept=False)
        agent.decider = Judge()
        with mock.patch("jcc.decide_learn.examples", return_value=[]), mock.patch("jcc.decide_learn.refit_soon"):
            agent.say("open the calendar please", chat, spoken=True, heard=True)
            self.assertIn(SECRET, seen[-1], "in any other chat the judge is told what JARVIS said last")
            agent.used_kept(chat, self.last(chat))
            for where in (chat, None):                     # (None: a line heard before any chat is open)
                agent.say("open the calendar please", where, spoken=True, heard=True)
                self.assertNotIn(SECRET, seen[-1])
                self.assertIn("open the calendar", seen[-1])
            turn = assistant.Turn("r9", chat, "x", True, None)
            turn.text = f"is it still {SECRET}"
            with agent.lock:
                agent.turns[chat] = turn
            agent.weigh("open the calendar please", chat, "working")
            with agent.lock:
                agent.turns.pop(chat)
        self.assertEqual(len(seen), 4)
        self.assertNotIn(SECRET, seen[-1])
        self.assertIn('"jarvis_was": "working"', seen[-1])

    def last(self, chat):
        return assistant.Chats(self.cfg).get(chat)["messages"][-1]["receipt"]


if __name__ == "__main__":
    unittest.main()
