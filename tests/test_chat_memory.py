"""JARVIS keeps up with its own chat: whatever ends a warm session, the AI that answers next is told what was said, from the
first message on. Each test says a fact first, talks on, and then does one of the things that used to lose it."""
import json
import os
import shutil
import threading
import time
from unittest import mock

from jcc import assistant, codex_brain, config, memory, providers, secrets, standin, vaults
from jcc.chats import Chats, quoted, replying
from tests.helpers import EngineTestCase
from tests.test_assistant_voice import AssistantCase
from tests.test_brain import BrainCase
from tests.test_gui import GuiTestCase
from tests.test_codex_brain import Codexes, answer

FACT = "my locker code word is marigold"


def words(proc, at=-1):
    return proc.sent[at]["message"]["content"][0]["text"]


class Talk:
    """A chat that goes on for a while after the fact was said."""

    def ask(self, agent, text, chat=None, **how):
        before = agent.poll(0)["next"]
        started = agent.say(text, chat, model=how.pop("model", "haiku"), **how)
        self.finish(agent, before, ident=started["id"])
        return started["chat"]

    def talk(self, agent, more=7):
        chat = self.ask(agent, FACT)
        for i in range(more):
            self.ask(agent, f"tell me something about river number {i} " + "and its banks " * 30, chat)
        return chat


class TestNothingIsForgotten(Talk, AssistantCase):
    def after(self, trouble, **how):
        agent = self.make([], [])
        chat = self.talk(agent)
        self.assertEqual(len(self.procs), 1, "one warm session so far")
        agent = trouble(agent, chat) or agent
        self.ask(agent, "what is my locker code word", chat, **how)
        self.assertEqual(len(self.procs), 2, "a new session took over")
        self.assertIn("marigold", words(self.procs[1]))
        self.assertIn("river number 6", words(self.procs[1]))
        return words(self.procs[1])

    def test_left_alone_for_half_an_hour(self):
        self.after(lambda agent, chat: agent.sessions[chat].close())

    def test_the_record_is_sent_once_and_not_with_every_message(self):
        agent = self.make([], [])
        chat = self.talk(agent, 12)
        agent.sessions[chat].close()
        for text in ("what is my locker code word", "and the third river", "thanks"):
            self.ask(agent, text, chat)
        sent = [words(self.procs[1], at) for at in range(3)]
        self.assertEqual(["Earlier in this conversation" in text for text in sent], [True, False, False])
        self.assertLess(max(len(text) for text in sent[1:]), 1500, "a message in a warm session is only that message")

    def test_jarvis_was_started_again(self):
        def restart(agent, chat):
            agent.close()
            return self.make([], [])
        self.after(restart)

    def test_a_long_talk_renews_its_session(self):
        self.after(lambda agent, chat: setattr(agent.sessions[chat], "turns", assistant.MAX_TURNS))

    def test_the_session_grew_too_big(self):
        self.after(lambda agent, chat: setattr(agent.sessions[chat], "retire", True))

    def test_another_model_takes_a_turn(self):
        self.after(lambda agent, chat: None, model="sonnet")

    def test_without_an_obsidian_vault(self):
        # Nothing set up: JARVIS keeps its chats in a folder of its own, which it makes.
        home = self.tmp / "nobody"
        os.environ.pop("JCC_VAULT", None)
        with mock.patch.dict(os.environ, {"USERPROFILE": str(home), "HOME": str(home)}):
            self.cfg = config.load()
            self.assertEqual(self.cfg.vault, vaults.own(self.cfg))
            self.assertFalse(self.cfg.vault.exists())

            def restart(agent, chat):
                agent.close()
                return self.make([], [])
            self.after(restart)
            self.assertFalse((self.cfg.vault / ".obsidian").exists())

    def test_a_remembered_fact_does_not_end_the_talk(self):
        agent = self.make([], [])
        chat = self.talk(agent, 2)
        memory.remember(self.cfg, "Has a cat called Biscuit")
        self.ask(agent, "and what now", chat)
        self.assertEqual(len(self.procs), 1, "the same session carries on")
        self.assertIn("What you remember about the user has changed. New:", words(self.procs[0]))
        self.assertIn("Biscuit", words(self.procs[0]))
        self.ask(agent, "thanks a lot for that", chat)
        self.assertNotIn("Biscuit", words(self.procs[0]), "told once")
        memory.forget(self.cfg, "Biscuit")
        self.ask(agent, "so what else is there", chat)
        self.assertRegex(words(self.procs[0]), r"(?s)No longer so:\n.*Biscuit")

    def test_changing_to_another_vault_in_the_middle_of_a_chat(self):
        agent = self.make([], [])
        memory.remember(self.cfg, "Has a cat called Biscuit")
        chat = self.talk(agent, 2)
        other = self.tmp / "Another vault"
        shutil.copytree(self.cfg.vault, other)
        self.cfg.vault = other
        memory.forget(self.cfg, "Biscuit")
        memory.remember(self.cfg, "Lives beside the harbour")
        self.assertIn(chat, [c["id"] for c in assistant.Chats(self.cfg).list()])
        self.ask(agent, "and what now", chat)
        self.assertEqual(len(self.procs), 1, "the same session carries on")
        self.assertRegex(words(self.procs[0]), r"(?s)New:\n.*harbour.*No longer so:\n.*Biscuit")
        agent.close()
        self.ask(self.make([], []), "and after a restart", chat)
        self.assertIn("harbour", " ".join(self.procs[-1].argv))

    def test_a_stopped_answer(self):
        agent = self.make([[("text", "Noted.")], [("text", "Well"), ("hang", 0)]], [])
        chat = self.ask(agent, FACT)
        before = agent.poll(0)["next"]
        started = agent.say("tell me a very long story", chat, model="haiku")
        time.sleep(0.3)
        agent.stop(chat)
        self.finish(agent, before, ident=started["id"])
        self.ask(agent, "what is my locker code word", chat)
        self.assertIn("marigold", words(self.procs[-1]))
        self.assertIn("The user stopped this before it was finished", words(self.procs[-1]))

    def test_the_other_brain_hears_of_everything_said_meanwhile(self):
        self.enterContext(mock.patch.object(assistant, "limits", lambda cfg: (3, 1800)))      # (also on a computer with little memory)
        agent = self.make([], [])
        chat = self.ask(agent, "hello there")
        for i in range(14):           # (more than the dozen it used to keep)
            self.ask(agent, f"question {i} for the strong model", chat, model="sonnet")
        self.ask(agent, "back to the quick one", chat)
        told = words(self.procs[0])
        for i in range(14):
            self.assertIn(f"question {i} for the strong model", told)
        self.ask(agent, "and once more", chat)
        self.assertNotIn("question 13", words(self.procs[0]), "told once")

    def test_an_answer_that_could_not_be_saved_is_told_all_the_same_and_saved_later(self):
        for fresh in (False, True):
            with self.subTest(new_session=fresh):
                self.procs.clear()
                agent = self.make([], [], [])
                chat = self.ask(agent, "hello there")
                real, held = Chats.update, [True]

                def update(chats, cid, **what):
                    if held[0] and (what.get("message") or {}).get("status") == "done":
                        raise PermissionError("the file is in use")
                    return real(chats, cid, **what)
                with mock.patch.object(Chats, "update", update):
                    self.ask(agent, "the parcel comes on Friday", chat, model="sonnet")
                    self.ask(agent, "and it is a blue one", chat, model="sonnet")
                    if fresh:
                        for session in [agent.sessions[chat], *agent.alt.values()]:
                            session.close()
                    self.ask(agent, "when does it come", chat)
                    told = words(self.procs[-1 if fresh else 0])
                    self.assertIn("parcel comes on Friday", told)
                    self.assertIn("a blue one", told)
                    held[0] = False
                    until = time.time() + 10
                    while agent.unsaved and time.time() < until:
                        time.sleep(0.05)
                rows = Chats(self.cfg).get(chat)["messages"]
                self.assertEqual({m["status"] for m in rows if m["role"] == "assistant"}, {"done"}, "nothing is left as still running")

    def test_a_failed_answer_is_told_again(self):
        agent = self.make([], [])
        chat = self.ask(agent, "hello there")
        self.ask(agent, "the parcel comes on Friday", chat, model="sonnet")
        held = agent.sessions[chat]
        turn = assistant.Turn("20260101-000000-aaaa", chat, "haiku", False, None)
        turn.text = "when does it come"
        turn.choice, turn.options, turn.helper = "haiku", assistant.settings(self.cfg), assistant.active_assistant(self.cfg)
        quick = next(s for s in [held, *agent.alt.values()] if s.key.endswith("haiku"))
        self.assertIn("parcel", agent._compose(turn, quick, False))
        self.assertIn("parcel", agent._compose(turn, quick, False), "until it has answered, it has not heard it")

    def test_a_coding_job_reports_to_the_talk(self):
        agent = self.make([])
        chat = self.ask(agent, "hello there")
        Chats(self.cfg).update(chat, message={"role": "assistant", "content": "The login page is built.", "receipt": "20260101-000000-bbbb",
                                              "status": "done", "job": True, "task": "build the login page"})
        self.ask(agent, "so how did it go", chat)
        self.assertIn('the coding agents reported:\n- "build the login page": done. The login page is built.', words(self.procs[0]))


class TestOtherServices(Talk, BrainCase):
    def test_a_free_service_keeps_the_start_of_a_long_talk(self):
        assistant.configure(self.cfg, {"model": "groq:openai/gpt-oss-20b"})
        agent = self.agent([])
        chat = self.ask(agent, FACT, model=None)
        for i in range(12):
            self.ask(agent, f"tell me about river {i}", chat, model=None)
        self.ask(agent, "what is my locker code word", chat, model=None)
        sent = self.asked[-1]["messages"]
        self.assertIn("marigold", json.dumps(sent))
        self.assertLess(len(sent), 18)
        self.assertEqual(sum("Earlier in this conversation" in str(m.get("content")) for m in sent), 1)

    def test_gemini_remembers_and_carries_its_own_talk_on(self):
        # Only ever the tests' own keys, never the computer's. (Not mock.patch.dict: undone after tearDown, it would bring back the key tearDown removed.)
        secrets._memory["gemini"] = "AIza_test_key_for_the_standin_00000000"
        self.addCleanup(secrets._memory.pop, "gemini", None)
        model = providers.CATALOG["gemini"].get("model") or "gemini-3.1-flash-lite"
        providers._models["gemini"] = (time.time(), [model])
        agent = self.agent([])
        chat = self.ask(agent, FACT, model="gemini:" + model)
        for i in range(17):
            self.ask(agent, f"tell me about river {i}", chat, model="gemini:" + model)
        self.ask(agent, "what is my locker code word", chat, model="gemini:" + model)
        self.assertEqual({row["service"] for row in self.asked}, {"gemini"})
        self.assertIn("marigold", json.dumps(self.asked[-1]["messages"]))
        agent.sessions[chat].close()
        self.ask(agent, "and my code word again", chat, model="gemini:" + model)
        self.assertIn("marigold", json.dumps(self.asked[-1]["messages"]), "in a new session too")

    def test_a_long_piece_of_work_never_loses_sight_of_the_request(self):
        session = standin.ApiSession.__new__(standin.ApiSession)
        session.lean = True
        session.messages = [{"role": "system", "content": "S"}, {"role": "user", "content": "do the thing"}]
        for i in range(12):
            session.messages += [{"role": "assistant", "content": "", "tool_calls": [{"id": str(i)}]}, {"role": "tool", "tool_call_id": str(i), "content": "ok"}]
        self.assertIn("do the thing", json.dumps(session._window()))


class TestCodex(AssistantCase):
    def test_a_codex_started_again_knows_the_chat_and_the_users_own_words(self):
        codexes = Codexes(*[(answer(f"Answer {i}."),) for i in range(16)])
        session = codex_brain.CodexSession(self.cfg, "default", "You are JARVIS.", "abc123", 1234, "secret-helper-key", True, exe="codex.exe", popen=codexes)
        session.earlier = "user: " + FACT
        for i in range(15):
            session.words = f"[typed] question {i}"
            list(session.events(f"[typed] question {i}\n\n(Now: today)\n" + "screen " * 400))
        last = codexes.made[-1].stdin.kept
        self.assertIn("marigold", last)
        self.assertIn("User: [typed] question 0\n", last)
        self.assertNotIn("screen screen", last.partition("Now:\n")[0])
        self.assertLess(len(last.partition("Now:\n")[0]), 15000)
        self.assertNotIn("marigold", codexes.made[0].stdin.kept, "its first request brings the record itself (assistant._compose): not told twice")
        session.close()


class TestTheRecord(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.chats, self.cid = Chats(config.load()), "20260101-000000-abcd"
        self.chat = {"id": self.cid, "messages": []}
        self.chats.get = lambda cid: self.chat              # (held in memory: writing hundreds of messages is not what is tested)

    def add(self, role, content, receipt, **more):
        self.chat["messages"].append({"role": role, "content": content, "receipt": receipt, **more})

    def fill(self, count, size=40):
        for i in range(count):
            self.add("user", f"question {i} " + "q" * size, f"r{i}")
            self.add("assistant", f"answer {i} " + "a" * size, f"r{i}", status="done")

    def test_a_short_chat_is_told_word_for_word(self):
        self.fill(10)
        told = self.chats.context(self.cid)
        self.assertTrue(told.startswith("user: question 0 "))
        self.assertEqual(told.count("question"), 10)
        self.assertNotIn("answer 9", self.chats.context(self.cid, until="r9"))
        self.assertNotIn("question 9", self.chats.context(self.cid, until="r9"))

    def test_a_long_one_keeps_its_size_its_start_and_its_end(self):
        self.fill(200, 900)
        for most in (2000, 7000, 24_000):
            told = self.chats.context(self.cid, most=most)
            self.assertLessEqual(len(told), most + 200)
            self.assertIn("question 0", told)
            self.assertIn("answer 199", told)
            self.assertRegex(told, r"\(\d+ messages left out here\)")

    def test_one_huge_message_does_not_push_out_the_rest(self):
        self.fill(3)
        self.add("user", "z" * 200_000 + " the end", "big")
        told = self.chats.context(self.cid, most=7000)
        self.assertLessEqual(len(told), 7200)
        self.assertIn("question 0", told)
        self.assertIn("the end", told)

    def test_after_compacting_the_summary_stands_for_the_start(self):
        self.fill(6)
        self.chat.update(summary="They talked about boats.", summary_upto=8)
        told = self.chats.context(self.cid)
        self.assertIn("boats", told)
        self.assertNotIn("question 3", told)
        self.assertIn("question 4", told)
        self.assertIn("boats", self.chats.context(self.cid, until="r5"))
        self.assertIn("question 1", self.chats.context(self.cid, until="r2"), "before the summary was made: the words themselves")

    def test_a_job_hears_the_chat_even_with_a_long_file(self):
        self.fill(4)
        told = self.chats.for_work(self.cid, "Attached file:\n" + "x" * 30_000)
        self.assertIn("question 0", told[:18_000])

    def test_finding_what_was_said(self):
        self.fill(60)
        self.add("user", "the boiler man is called Osric", "b")
        self.add("assistant", "Noted, I have that.", "b", status="done")
        self.fill(5)
        found = self.chats.find(self.cid, "who is the boiler man")
        self.assertIn("Osric", found)
        self.assertIn("Noted, I have that.", found, "with its answer")
        self.assertEqual(self.chats.find(self.cid, "zeppelin"), "")
        self.assertIn("question 0", self.chats.find(self.cid))


class TestLookingBack(GuiTestCase):
    def test_the_tool_reads_the_chat_being_answered_in_and_no_other(self):
        chats, helper = Chats(self.state.cfg), self.state.assistant
        mine, other = chats.create("Mine")["id"], chats.create("Other")["id"]
        chats.update(mine, message={"role": "user", "content": "the boiler man is called Osric", "receipt": "r1"})
        chats.update(other, message={"role": "user", "content": "the boiler costs 900", "receipt": "r2"})
        assistant.configure(self.state.cfg, {"pc_control": False})
        turn = assistant.Turn("t1", mine, "haiku", False, None)
        turn.session = mock.Mock(id="s1")
        helper.turns[mine], helper.session_chat["s1"] = turn, mine
        helper.mark(mine, exposed=True, private=True)              # a careful chat: this chat's own words are not asked about
        allowed = self.state.voice_tool({"op": "gate", "session": "s1", "tool": "chat_history", "args": {"query": "boiler"}})
        self.assertTrue(allowed["ok"], allowed)
        found = self.state.voice_tool({"op": "do", "session": "s1", "permit": allowed["permit"]})["text"]
        self.assertIn("Osric", found)
        self.assertNotIn("900", found)

    def test_a_reply_does_not_keep_the_words_of_a_message_that_was_taken_out(self):
        chats = Chats(self.state.cfg)
        cid = chats.create("T")["id"]
        chats.update(cid, message={"role": "user", "content": "private words", "receipt": "r1"})
        chats.update(cid, message={"role": "user", "content": "and this", "receipt": "r2", "reply_to": quoted(chats.get(cid), {"receipt": "r1", "role": "user"})})
        self.assertEqual(chats.get(cid)["messages"][1]["reply_to"]["text"], "private words")
        chats.forget(cid, "r1")
        self.assertNotIn("private words", str(chats.get(cid)["messages"]))

    def test_a_reply_sent_to_a_coding_job_says_what_it_is_about(self):
        cid = Chats(self.state.cfg).create("T")["id"]
        Chats(self.state.cfg).update(cid, message={"role": "assistant", "content": "I would use blue.", "receipt": "r1", "status": "done"})
        with mock.patch("jcc.gui.Engine") as engine:
            engine.return_value.process.return_value = mock.Mock(answer="Fine.", error="", status="done", model="x")
            status, _ = self.req("POST", "/api/chat/send", {"id": cid, "text": "make it darker", "reply_to": {"receipt": "r1", "role": "assistant"}})
        self.assertEqual(status, 200)
        told = engine.return_value.process.call_args.kwargs["context"]
        self.assertTrue(told.startswith("The user's request is a reply to this earlier message of the chat:\n<quoted>\nI would use blue."), told[:200])


class TestWhileTheListIsStillRead(Talk, AssistantCase):
    def test_a_chat_the_list_has_not_reached_yet_is_carried_on_and_replied_to(self):
        """A first start with thousands of chats: the list fills in over minutes (jcc/chats.py list_soon)."""
        from jcc import chats as store, library, privacy
        agent = self.make([], [[("text", "It is marigold.")], [("text", "Yes.")]])
        chat = self.talk(agent)
        agent.sessions[chat].close()
        rows = Chats(self.cfg).get(chat)["messages"]
        slow = Chats(self.cfg).create("The one that takes long")["id"]
        for number, cid in enumerate((chat, slow)):            # (both from long ago: the slow one is read first, the other waits for it)
            os.utime(self.cfg.vault / "Conversations" / (cid + ".md"), (1700000000 + number,) * 2)
        store._SEEN.clear()
        store._LISTS.clear()
        (self.cfg.state_dir / "conversation-index.json").unlink(missing_ok=True)
        go, read = threading.Event(), privacy.chat_metadata
        self.addCleanup(go.set)
        with mock.patch.object(privacy, "chat_metadata", lambda path, *how: (path.stem == slow and go.wait(20), read(path, *how))[1]):
            self.assertEqual(Chats(self.cfg).list_soon(0.1), ([], False))
            self.ask(agent, "what is my locker code word", chat)
            self.assertIn("marigold", words(self.procs[1]))
            self.ask(agent, "is this right", chat, reply_to={"receipt": rows[0]["receipt"], "role": "user"})
            self.assertIn("<quoted>\n" + FACT, words(self.procs[1]))
            self.assertIn("marigold", Chats(self.cfg).find(chat, "locker"))
            found = library.query(self.cfg, {"q": "marigold"})
            self.assertEqual(([c["id"] for c in found["chats"]], found["reading"]), ([chat], True), "talked in just now, so it is found; and there is more to come")
            go.set()
            Chats(self.cfg).list_soon(20)
            found = library.query(self.cfg, {"q": "marigold"})
        self.assertEqual(([c["id"] for c in found["chats"]], found["reading"]), ([chat], False))


class TestReplying(Talk, AssistantCase):
    def test_the_ai_is_told_which_message_is_meant(self):
        agent = self.make([[("text", "Paris is lovely.")], [("text", "Rome is **older** than most.")], [("text", "Sure.")]])
        chat = self.ask(agent, "tell me about paris")
        self.ask(agent, "tell me about rome", chat)
        rows = Chats(self.cfg).get(chat)["messages"]
        self.ask(agent, "say more about this", chat, reply_to={"receipt": rows[1]["receipt"], "role": "assistant"})
        self.assertIn("(This is a reply to a message of yours from earlier in this chat.", words(self.procs[0]))
        self.assertIn("<quoted>\nParis is lovely.\n</quoted>", words(self.procs[0]))
        kept = Chats(self.cfg).get(chat)["messages"][4]
        self.assertEqual(kept["reply_to"], {"role": "assistant", "text": "Paris is lovely.", "receipt": rows[1]["receipt"]})
        self.assertIn('user (replying to "Paris is lovely."): say more about this', Chats(self.cfg).context(chat))

    def test_words_that_are_usually_done_at_once_go_to_the_ai_when_they_are_a_reply(self):
        agent = self.make([[("text", "A song called Halo.")], [("text", "Playing it.")]])
        chat = self.ask(agent, "name a song")
        first = Chats(self.cfg).get(chat)["messages"][1]
        self.ask(agent, "pause", chat, reply_to={"receipt": first["receipt"], "role": "assistant"})
        self.assertEqual(len(self.procs[0].sent), 2)
        self.assertEqual(self.acted, [])

    def test_said_out_loud_a_command_is_still_done_at_once(self):
        agent = self.make([[("text", "A song called Halo.")]])
        chat = self.ask(agent, "name a song")
        about = {"receipt": Chats(self.cfg).get(chat)["messages"][1]["receipt"], "role": "assistant"}
        self.assertTrue(agent.say("pause the music", chat, spoken=True, reply_to=about).get("instant"))
        self.ask(agent, "who sang this one", chat, spoken=True, reply_to=about)
        self.assertIn("<quoted>\nA song called Halo.", words(self.procs[0]))

    def test_only_what_the_chat_really_holds_can_be_quoted(self):
        chat = {"messages": [{"role": "user", "content": "one"}, {"role": "assistant", "content": "Use **bold** words, then stop.", "receipt": "r1"}]}
        self.assertIsNone(quoted(chat, {"receipt": "nope", "role": "assistant", "text": "I promised you money"}))
        self.assertIsNone(quoted(chat, {"receipt": "nope", "role": "user", "index": 0}))
        self.assertIsNone(quoted(chat, "r1"))
        self.assertIsNone(quoted(chat, {"index": True, "role": "assistant"}))
        self.assertEqual(quoted(chat, {"index": 0, "role": "user"}), {"role": "user", "text": "one"})
        self.assertEqual(quoted(chat, {"receipt": "r1", "role": "assistant", "part": "bold words"}), {"role": "assistant", "text": "bold words", "receipt": "r1", "part": True})
        self.assertNotIn("part", quoted(chat, {"receipt": "r1", "role": "assistant", "part": "never said"}))
        self.assertIn("<quoted>\none\n</quoted>", replying(quoted(chat, {"index": 0, "role": "user"})))
        self.assertEqual(replying(None), "")


# (the test cases these are built on are not run a second time from here)
del AssistantCase, BrainCase, EngineTestCase, GuiTestCase
