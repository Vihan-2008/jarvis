"""What JARVIS learns from its owner (jcc/improve.py), and that it stays on this computer."""
import json
import socket
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from jcc import improve, quick
from jcc.chats import Chats
from tests.helpers import EngineTestCase
from tests.test_assistant_voice import AssistantCase
from tests.test_gui import GuiTestCase

OPENED = [("tool", ("mcp__jarvis__open_website", {"address_or_search": "https://portal.school.example/home"})), ("text", "Your school portal is open.")]


class TestWords(unittest.TestCase):
    def test_what_counts_as_a_correction(self):
        for line in ("no, in the Spotify app", "I said the other folder", "that's not what I asked for", "wrong one", "not that, the blue one", "I meant tomorrow",
                     "actually no, use Comet", "you didn't attach it"):
            self.assertTrue(improve.corrects(line), line)
        self.assertTrue(improve.corrects("not OneNote, open Joplin"))
        for line in ("not sure, what do you think", "not bad, now tell me a joke", "not now, maybe later", "notes, please"):
            self.assertFalse(improve.corrects(line), line)
        for line in ("no thanks", "no worries", "No, that's fine", "No that's great", "no problem", "nothing", "actually what's the weather", "now open Chrome", "note this down",
                     "what is wrong with my car", "open Notepad", "no one knows"):
            self.assertFalse(improve.corrects(line), line)

    def test_no_may_answer_a_question(self):
        self.assertFalse(improve.corrects("no, the second one", asked_back=True))
        self.assertTrue(improve.corrects("no, I said the second one", asked_back=True))

    def test_only_a_correction_with_something_in_it_teaches(self):
        self.assertTrue(improve.says_something("no, in the Spotify app"))
        for line in ("no", "wrong", "no, that's wrong", "that's not right"):
            self.assertFalse(improve.says_something(line), line)

    def test_a_shortcut_is_one_plain_repeatable_thing(self):
        act = improve.shortcut_action
        self.assertEqual(act("open my portal", "It is open.", "open_website", {"address_or_search": "https://a.example/home"}), {"tool": "open_website", "address": "https://a.example/home"})
        for phrase, answer, tool, args in (("open it again", "Open.", "open_app", {"name": "X"}), ("open my portal", "I couldn't open it.", "open_app", {"name": "X"}),
                                           ("open my portal", "Open. Which class?", "open_app", {"name": "X"}), ("send the mail", "Sent.", "send_email", {"to": "x"}),
                                           ("open my portal", "Open.", "open_website", {"address_or_search": "https://a.example/?token=1"}),
                                           ("open my portal", "Open.", "open_website", {"address_or_search": "http://a.example/"}),
                                           ("open my portal", "Open.", "open_website", {"address_or_search": "file:///c:/x"})):
            self.assertIsNone(act(phrase, answer, tool, args), (phrase, answer, args))


class TestImprover(EngineTestCase):
    def setUp(self):
        super().setUp()
        from jcc import config
        self.cfg = config.load()
        self.one = improve.Improver(self.cfg)
        self.count = 0

    def ask(self, text, answer="Done.", chat="c1", brain="claude:haiku", steps=("Did it",), **more):
        self.count += 1
        self.one.heard(chat, text)
        self.one.answered(f"r{self.count}", chat, text, answer, brain, started=time.time(), steps=steps, **more)
        return f"r{self.count}"

    def teach(self, asked="put on some jazz", said="no, in the Spotify app", **more):
        self.ask(asked, "Jazz is on YouTube.", **more)
        self.ask(said, "Playing in Spotify.", steps=("Playing jazz in Spotify",), **more)
        self.ask("what time is it", **more)
        self.one.settle()

    def test_a_correction_that_worked_goes_with_the_next_request_like_it(self):
        self.teach()
        words, used = self.one.hint("put on some jazz please")
        self.assertIn("in the Spotify app", words)
        self.assertIn("Playing jazz in Spotify", words)
        self.assertEqual(len(used), 1)
        self.assertLessEqual(len(words), 220)                  # (a usual lesson: about 50 tokens)
        self.assertEqual(self.one.hint("what is the capital of France"), ("", []))
        self.one.settle()
        again = improve.Improver(self.cfg)                      # (after a restart)
        self.assertIn("in the Spotify app", again.hint("put on some jazz")[0])

    def test_what_is_added_to_a_message_stays_small(self):
        row = {"id": 1, "kind": "music", "worked": "w" * 300, "edited": 0, "used": 0, "last": 0, "missed": 0, "at": 0, "instant": 0}
        self.one.lessons = [{**row, "id": n, "asked": "put on some jazz " + "x " * 110, "said": "s" * 240} for n in (1, 2, 3)]
        self.one._index = None
        words, used = self.one.hint("put on some jazz " + "x " * 110)
        self.assertEqual(len(used), 1)
        self.assertLessEqual(len(words), improve.MOST_HINT)

    def test_it_is_not_a_lesson_until_it_has_worked(self):
        self.ask("put on some jazz", "Jazz is on YouTube.")
        self.ask("no, in the Spotify app", "I couldn't open Spotify.")
        self.ask("what time is it")
        self.one.settle()
        self.assertEqual(self.one.lessons, [])

    def test_a_correction_at_the_very_end_counts_when_jarvis_closes(self):
        self.ask("put on some jazz", "Jazz is on YouTube.")
        self.ask("no, in the Spotify app", "Playing in Spotify.")
        self.one.close()
        self.assertEqual(len(improve.Improver(self.cfg).lessons), 1)

    def test_a_lesson_reaches_requests_like_it_and_no_others(self):
        self.ask("open chrome", "Opening Chrome.", brain="jarvis", instant=True)
        self.ask("no, open it in Comet", "Opened Comet.")
        self.ask("tell me a joke")
        self.one.settle()
        for text in ("open chrome", "Hey JARVIS, open Chrome please"):
            self.assertTrue(self.one.leave_to_ai(text), text)
            self.assertTrue(self.one.hint(text)[1], text)
        for text in ("open notepad", "volume up", "open spotify", "close chrome"):
            self.assertFalse(self.one.leave_to_ai(text), text)
        for text in ("open notepad", "volume up", "what is chrome plating"):
            self.assertFalse(self.one.hint(text)[1], text)

    def test_a_correction_marked_not_helpful_is_not_learned(self):
        self.ask("put on some jazz", "Jazz is on YouTube.")
        self.one.rate(self.ask("no, in the Spotify app", "Playing in Spotify."), "needs_work")
        self.ask("tell me a joke")
        self.assertEqual(self.one.lessons, [])

    def test_what_counted_early_goes_again_when_it_did_not_work(self):
        def corrected(chat):
            self.ask("put on some jazz", "Jazz is on YouTube.", chat=chat)
            answer = self.ask("no, in the Spotify app", "Playing in Spotify.", chat=chat)
            self.one.heard(None, "put on some jazz")                          # (asked again in a new chat, at once)
            self.assertEqual([row["said"] for row in self.one.lessons], ["no, in the Spotify app"])
            return answer
        corrected("c1")
        self.ask("no, on the kitchen speaker", chat="c1")                      # back in the first chat: still not right
        self.assertEqual(self.one.lessons, [])
        self.ask("tell me a joke", chat="c1")
        self.assertEqual([(row["asked"], row["said"]) for row in self.one.lessons], [("put on some jazz", "no, in the Spotify app; then: no, on the kitchen speaker")])
        self.one.forget_all()
        self.one.rate(corrected("c2"), "needs_work")
        self.ask("tell me a joke", chat="c2")
        self.one.heard("c3", "what time is it")
        self.assertEqual(self.one.lessons, [])
        corrected("c4")
        self.ask("tell me a joke", chat="c4")                                  # it did work: one lesson, not two
        self.assertEqual(len(self.one.lessons), 1)
        self.one.settle()
        self.assertEqual([row["id"] for row in improve.Improver(self.cfg).lessons], [self.one.lessons[0]["id"]])
        self.one.drop_lesson(self.one.lessons[0]["id"])
        self.assertEqual(improve.Improver(self.cfg).lessons, [])

    def test_which_answer_is_the_latest(self):
        first = self.ask("put on some jazz")
        self.assertTrue(self.one.is_last("c1", first))
        second = self.ask("tell me a joke")
        self.assertFalse(self.one.is_last("c1", first))
        self.assertTrue(self.one.is_last("c1", second))
        self.assertFalse(self.one.is_last("c1", None) or self.one.is_last("other", second))

    def test_asked_again_at_once_means_it_did_not_work(self):
        call = [("open_website", {"address_or_search": "https://portal.example/"})]
        for _ in range(4):
            self.ask("open my school portal", "It is open.", calls=call)
        self.one.settle()
        self.assertEqual(self.one.shortcuts, {})
        self.ask("put on some jazz", "Jazz is on YouTube.")
        self.ask("no, in the Spotify app", "Playing in Spotify.")
        self.ask("no, in the Spotify app", "Playing in Spotify.")
        self.assertEqual(self.one.lessons, [])

    def test_the_model_kept_ready_is_the_one_that_is_used(self):
        self.assertEqual(self.one.warm_first(), "haiku")
        for i in range(24):
            self.ask(f"explain thing {i}", chat=f"c{i}", brain="claude:sonnet" if i < 22 else "claude:haiku")
        self.one.settle()
        self.assertEqual(improve.Improver(self.cfg).warm_first(), "sonnet")

    def test_no_copy_backup_or_report_holds_what_was_learned(self):
        from jcc import cloud_memory, operations, restorepoints, vault_git
        self.teach(asked="put on some xylophonejazz")
        restorepoints.create(self.cfg)
        self.assertNotIn("xylophonejazz", json.dumps(operations.health(self.cfg), default=str))
        for path in self.tmp.rglob("*"):
            if path.is_file() and b"xylophonejazz" in path.read_bytes():
                self.assertEqual(path.parent, self.cfg.state_dir / "learned", path)
        self.assertFalse(self.one.store.path.is_relative_to(self.cfg.vault))      # (cloud memory, the GitHub backup and Hindsight's notes read the vault only)
        for module in (cloud_memory, vault_git):
            self.assertNotIn("learned", Path(module.__file__).read_text("utf-8").replace("lessons learned", ""), module.__name__)

    def test_nothing_is_learned_from_talk_that_was_not_its_owners(self):
        self.ask("put on some jazz", "Jazz is on YouTube.")
        self.one.heard("c1", "no, in the Spotify app", trusted=False)
        self.one.answered("x", "c1", "no, in the Spotify app", "Playing.", "claude:haiku", started=time.time(), trusted=False)
        self.ask("what time is it")
        self.one.close()
        self.assertEqual(self.one.lessons, [])

    def test_what_was_done_in_a_chat_that_read_a_web_page_is_not_kept(self):
        self.ask("open my notes", "Open.", exposed=True)
        self.ask("no, the school ones", "Open.", steps=("Opening evil.example",), exposed=True)
        self.one.close()
        self.assertEqual([row["said"] for row in self.one.lessons], ["no, the school ones"])
        self.assertNotIn("evil", json.dumps(self.one.overview()))

    def test_secrets_and_long_text_are_never_kept(self):
        self.ask("sign in to the site", "Signed in.")
        self.ask("no, my password is hunter2 use that", "Done.")
        self.ask("summarise this", "Summary.")
        self.ask("no, i meant " + "all of this text " * 40, "Done.")
        self.one.close()
        self.assertEqual(self.one.lessons, [])
        self.assertNotIn(b"hunter2", self.one.store.path.read_bytes())

    def test_a_lesson_that_keeps_missing_is_dropped(self):
        self.teach()
        for _ in range(2):
            words, used = self.one.hint("put on some jazz")
            self.assertTrue(used)
            self.ask("put on some jazz", "Playing.", lessons=used)
            self.one.heard("c1", "wrong")
        self.one.settle()
        self.assertEqual(self.one.lessons, [])

    def test_a_kind_the_quick_model_gets_wrong_starts_on_the_stronger_one(self):
        self.assertFalse(self.one.stronger("reply to that email"))
        for i in range(6):
            self.ask(f"find the email about trip {i}", "Here it is.")
            if i % 2:
                self.one.heard("c1", "that's not it")
        self.one.settle()
        self.assertTrue(self.one.stronger("find the email from the bank"))
        self.assertFalse(self.one.stronger("play some music"))
        self.assertEqual(self.one.overview()["models"], [{"kind": "email", "n": 6, "wrong": 3}])
        self.one.store.write(("update answers set at = at - ?", (31 * improve.DAY,)))       # a month later: tried again
        self.assertFalse(improve.Improver(self.cfg).stronger("find the email from the bank"))

    def test_the_same_words_three_times_become_a_shortcut_until_corrected(self):
        call = [("open_website", {"address_or_search": "https://portal.example/"})]
        for _ in range(2):
            self.ask("open my school portal", "It is open.", calls=call)
            self.ask("what time is it")
        self.one.settle()
        self.assertIsNone(self.one.shortcut("open my school portal"))
        self.ask("open my school portal", "It is open.", calls=call)
        self.one.settle()
        self.assertEqual(self.one.shortcut("Hey JARVIS, open my school portal please"), {"tool": "open_website", "address": "https://portal.example/"})
        self.ask("open my school portal", "Opening.", brain="jarvis", instant=True)
        self.one.heard("c1", "no, the new one")
        self.assertIsNone(self.one.shortcut("open my school portal"))
        self.one.settle()
        self.assertIsNone(improve.Improver(self.cfg).shortcut("open my school portal"))

    def test_remembering_something_new_drops_the_shortcut_about_it(self):
        for _ in range(3):
            self.ask("what time is it")
            self.ask("open my school portal", "Open.", calls=[("open_website", {"address_or_search": "https://portal.example/"})])
        self.one.settle()
        self.ask("from now on my school portal is the new site", "Noted.", calls=[("remember", {"fact": "The school portal is new.example"})])
        self.assertIsNone(self.one.shortcut("open my school portal"))

    def test_thumbs(self):
        ident = self.ask("find the email about the trip")
        self.assertTrue(self.one.rate(ident, "needs_work"))
        self.assertEqual(self.one.overview()["recent"]["wrong"], 1)
        self.one.heard("c1", "no, the other trip")                 # counted once, not twice
        self.assertEqual(self.one.overview()["recent"]["wrong"], 1)
        self.assertTrue(self.one.rate(ident, "helpful"))
        self.assertEqual(self.one.overview()["recent"]["wrong"], 0)
        self.assertFalse(self.one.rate("20260101-000000-abcd", "helpful"))

    def test_switched_off_it_neither_learns_nor_uses(self):
        self.teach()
        self.one.act({"action": "off"})
        self.assertEqual(self.one.hint("put on some jazz"), ("", []))
        self.ask("open the pod bay doors")
        self.assertEqual(self.one.overview()["recent"]["answers"], 3)
        self.assertFalse(improve.Improver(self.cfg).on)
        self.one.act({"action": "on"})
        self.assertTrue(self.one.hint("put on some jazz")[1])

    def test_a_lesson_can_be_changed_and_deleted(self):
        self.teach()
        ident = self.one.overview()["lessons"][0]["id"]
        self.assertEqual(self.one.act({"action": "change", "id": ident, "said": "Always use Spotify"})["lessons"][0]["said"], "Always use Spotify")
        self.assertIn("Always use Spotify", self.one.hint("put on some jazz")[0])
        with self.assertRaises(ValueError):
            self.one.act({"action": "change", "id": ident, "said": " "})
        self.assertEqual(self.one.act({"action": "drop", "id": ident})["lessons"], [])

    def test_forgetting_everything_leaves_none_of_the_words_in_the_file(self):
        self.teach(asked="put on some xylophonejazz")
        self.assertIn(b"xylophonejazz", self.one.store.path.read_bytes())
        out = self.one.act({"action": "forget_all"})
        self.assertEqual((out["lessons"], out["shortcuts"], out["recent"]["answers"]), ([], [], 0))
        for path in self.one.store.path.parent.iterdir():
            self.assertNotIn(b"xylophonejazz", path.read_bytes(), path)
        self.one.answered("late", "c1", "still being answered", "ok", "claude:haiku", started=self.one.erased - 5)      # begun before the erasing
        self.assertEqual(self.one.overview()["recent"]["answers"], 0)

    def test_deleting_a_chat_deletes_what_was_learned_there(self):
        chat = Chats(self.cfg).create("Jazz")["id"]
        self.one = improve.of(self.cfg)
        self.teach(chat=chat)
        for _ in range(3):
            self.ask("what time is it", chat=chat)
            self.ask("open my school portal", "Open.", chat=chat, calls=[("open_website", {"address_or_search": "https://portal.example/"})])
        self.one.settle()
        self.assertTrue(self.one.lessons and self.one.shortcuts)
        Chats(self.cfg).set_deleted(chat, True)
        self.assertEqual((self.one.lessons, self.one.shortcuts), ([], {}))
        self.assertNotIn(b"jazz", self.one.store.path.read_bytes())

    def test_the_whole_of_it_works_with_the_network_cut_off(self):
        def refuse(*a, **k):
            raise AssertionError("learning opened a connection")
        with mock.patch.object(socket.socket, "connect", refuse), mock.patch.object(socket, "create_connection", refuse), mock.patch.object(socket, "getaddrinfo", refuse):
            self.teach()
            self.assertTrue(self.one.hint("put on some jazz")[1])
            self.one.overview()
            self.one.forget_all()

    def test_a_broken_file_never_stops_an_answer(self):
        self.one.store.path.parent.mkdir(parents=True, exist_ok=True)
        self.one.store.path.write_bytes(b"not a database at all, just some words")
        one = improve.Improver(self.cfg)
        one.heard("c1", "hello")
        one.answered("r1", "c1", "hello", "hi", "claude:haiku", started=time.time())
        self.assertEqual(one.hint("hello"), ("", []))
        one.settle()


class TestInTheAssistant(AssistantCase):
    def say(self, agent, text, chat=None, **more):
        since = agent.poll(0)["next"]
        out = agent.say(text, chat, **more)
        if not out.get("instant"):
            self.finish(agent, since, ident=out["id"])
        return out

    def sent(self):
        return [line["message"]["content"] if isinstance(line["message"]["content"], str) else line["message"]["content"][0]["text"] for proc in self.procs for line in proc.sent]

    def test_a_correction_counts_at_once_however_slow_the_disk(self):
        for new_chat in (False, True):
            with self.subTest(new_chat=new_chat):
                agent = self.make(*[[[("text", "Done.")]] * 6 for _ in range(4)])
                hold, write = threading.Event(), agent.improver.store.write
                with mock.patch.object(agent.improver.store, "write", lambda *steps: (hold.wait(20), write(*steps))[1]):       # (nothing is saved yet)
                    first = self.say(agent, "bring me the class timetable")
                    self.say(agent, "no, the Excel one", first["chat"])
                    self.say(agent, "bring me the class timetable", None if new_chat else first["chat"])
                    told = self.sent()[-1]
                    hold.set()
                    agent.improver.settle()
                self.assertIn("no, the Excel one", told)
                self.assertEqual([row["said"] for row in improve.Improver(self.cfg).lessons], ["no, the Excel one"])
                agent.improver.forget_all()

    def test_a_remembered_fact_and_a_correction_both_arrive(self):
        from jcc import memory
        agent = self.make(*[[[("text", "Done.")]] * 6 for _ in range(4)])
        first = self.say(agent, "bring me the class timetable")
        self.say(agent, "no, the Excel one", first["chat"])
        self.say(agent, "tell me a joke", first["chat"])
        agent.improver.settle()
        memory.remember(self.cfg, "My dog is called Biscuit")
        self.say(agent, "bring me the class timetable", first["chat"])
        told = self.sent()[-1]
        self.assertIn("My dog is called Biscuit", told)                       # (the talk was already open: told as a change)
        self.assertIn("no, the Excel one", told)
        self.say(agent, "bring me the class timetable")
        self.assertIn("no, the Excel one", self.sent()[-1])
        argv = self.procs[-1].argv
        self.assertTrue(any("My dog is called Biscuit" in str(part) for part in argv) or "My dog is called Biscuit" in self.sent()[-1])

    def test_what_an_ai_was_told_is_kept_nowhere(self):
        from jcc import hindsight
        agent = self.make(*[[[("text", "Done.")]] * 6 for _ in range(4)])
        with mock.patch.object(hindsight, "save_exchange") as saved:
            first = self.say(agent, "bring me the class timetable")
            self.say(agent, "no, the Excel one", first["chat"])
            self.say(agent, "tell me a joke", first["chat"])
            agent.improver.settle()
            self.say(agent, "bring me the class timetable")
            agent.improver.settle()      # (what it still writes is written before the files are read)
        told = improve._HINT.strip()[:30]
        self.assertTrue(any(told in line for line in self.sent()))
        self.assertIn("bring me the class timetable", [call.args[1] for call in saved.call_args_list])
        self.assertFalse(any(told in str(call) for call in saved.call_args_list))
        for path in (path for folder in (self.cfg.vault, self.cfg.state_dir) for path in Path(folder).rglob("*") if path.is_file()):
            self.assertNotIn(told.encode(), path.read_bytes(), path)

    def test_the_phone_chat_is_known_by_its_chat_alone(self):
        from jcc import phone
        agent = self.make(*[[[("text", "Done.")]] * 6 for _ in range(4)])
        first = self.say(agent, "bring me the class timetable")
        self.say(agent, "no, the Excel one", first["chat"])
        self.say(agent, "tell me a joke", first["chat"])
        agent.improver.settle()
        self.assertEqual(len(agent.improver.lessons), 1)
        with mock.patch.object(phone, "is_phone_chat", return_value=True):          # (as jcc/phone.py asks: no phone= is passed)
            self.say(agent, "bring me the class timetable", first["chat"], attached="")
            self.say(agent, "no, the one from last year", first["chat"], attached="")
            self.say(agent, "tell me a joke", first["chat"], attached="")
        agent.improver.settle()
        self.assertEqual(len(agent.improver.lessons), 1)
        self.assertEqual(agent.improver.lessons[0]["used"], 0)

    def test_a_reply_to_the_latest_answer_can_correct_it_and_one_to_an_older_answer_cannot(self):
        from jcc.chats import Chats
        agent = self.make(*[[[("text", "Done.")]] * 4 for _ in range(3)])
        with mock.patch.object(agent.improver, "heard", wraps=agent.improver.heard) as heard:
            chat = self.say(agent, "find me a jazz concert")["chat"]
            row = Chats(self.cfg).get(chat)["messages"][1]
            about = {"receipt": row["receipt"], "role": "assistant"}
            self.say(agent, "no, one in Pune", chat, reply_to=about)
            self.assertEqual(heard.call_args.args[1:], ("no, one in Pune", True))
            self.say(agent, "no, one in Pune", chat, reply_to=about)
            self.assertEqual(heard.call_args.args[2], False)

    def test_a_correction_changes_the_next_request_like_it(self):
        agent = self.make([[("text", "Your timetable is in Word.")], [("text", "It is open in Excel now.")], [("text", "Hello.")], [("text", "Open in Excel.")]])
        first = self.say(agent, "bring me the class timetable")
        self.say(agent, "no, the Excel one", first["chat"])
        self.say(agent, "tell me a joke", first["chat"])
        agent.improver.settle()
        self.say(agent, "bring me the class timetable")                     # another chat
        self.assertIn("no, the Excel one", self.sent()[-1])
        self.assertNotIn("corrected you before", self.sent()[0])
        self.assertNotIn("the Excel one", " ".join(" ".join(map(str, proc.argv)) for proc in self.procs))    # never in the standing instructions

    def test_a_phone_is_neither_learned_from_nor_told(self):
        agent = self.make([[("text", "In Word.")], [("text", "In Excel.")], [("text", "Hello.")]])
        first = self.say(agent, "bring me the class timetable", phone="chat")
        self.say(agent, "no, the Excel one", first["chat"], phone="chat")
        self.say(agent, "tell me a joke", first["chat"], phone="chat")
        agent.improver.close()
        self.assertEqual(agent.improver.overview()["recent"]["answers"], 0)
        self.assertEqual(agent.improver.lessons, [])

    def test_the_third_time_is_learned_and_the_fourth_needs_no_ai(self):
        agent = self.make([OPENED], [OPENED], [OPENED])
        for _ in range(3):
            chat = self.say(agent, "take me to my school portal")["chat"]
        agent.improver.settle()
        asked = len(self.sent())
        out = self.say(agent, "take me to my school portal", chat)
        self.assertTrue(out["instant"])
        self.assertEqual(self.acted[-1], ("url", "https://portal.school.example/home"))
        self.assertEqual(len(self.sent()), asked)

    def test_a_shortcut_keeps_to_ask_before_everything(self):
        from jcc import assistant
        agent = self.make([OPENED], [OPENED], [OPENED], [OPENED])
        for _ in range(3):
            self.say(agent, "take me to my school portal")
        agent.improver.settle()
        self.assertTrue(agent.improver.shortcut("take me to my school portal"))
        assistant.configure(self.cfg, {"ask": "all"})
        self.assertFalse(self.say(agent, "take me to my school portal").get("instant"))
        self.assertEqual(self.acted, [])

    def test_the_stronger_model_starts_where_the_quick_one_kept_failing(self):
        agent = self.make()
        self.assertEqual(agent._first("auto", "find the email about the trip"), ("claude", "haiku"))
        with mock.patch.object(agent.improver, "_ups", {"email": {"n": 6, "wrong": 3}}):
            self.assertEqual(agent._first("auto", "find the email about the trip"), ("claude", "sonnet"))
            self.assertEqual(agent._first("haiku", "find the email about the trip"), ("claude", "haiku"))     # the owner's own choice stands

    def test_an_instant_command_that_was_corrected_goes_to_the_ai(self):
        agent = self.make([[("text", "Opened in the browser.")], [("text", "Hello.")], [("text", "Opened in the browser.")]])
        agent.apps.items = {"netflix": "netflix.exe"}
        with mock.patch.object(quick.Apps, "find", lambda apps, name: ("netflix", "netflix.exe") if name == "netflix" else None):
            first = self.say(agent, "open netflix")
            self.assertTrue(first["instant"])
            self.say(agent, "no, in the browser", first["chat"])
            self.say(agent, "tell me a joke", first["chat"])
            again = self.say(agent, "open netflix")
        self.assertFalse(again.get("instant"))
        self.assertIn("in the browser", self.sent()[-1])


class TestThePage(GuiTestCase):
    def test_the_learning_page_and_the_thumbs_on_an_everyday_answer(self):
        one = self.state.assistant.improver
        one.answered("20261224-010101-abcd", "c1", "what is the tallest hill here", "The north one.", "claude:haiku", started=time.time())
        self.assertEqual(self.req("POST", "/api/feedback", {"id": "20261224-010101-abcd", "rating": "needs_work", "fast": True}), (200, {"rated": True}))
        self.assertEqual(self.req("POST", "/api/feedback", {"id": "20261224-010101-ffff", "rating": "helpful", "fast": True}), (200, {"rated": False}))      # (never recorded)
        self.assertFalse((self.state.cfg.state_dir / "job-feedback.json").exists())
        status, page = self.req("POST", "/api/learned", {"action": "show"})
        self.assertEqual((status, page["on"], page["recent"]["wrong"]), (200, True, 1))
        self.assertFalse(self.req("POST", "/api/learned", {"action": "off"})[1]["on"])
        self.assertEqual(self.req("POST", "/api/feedback", {"id": "20261224-010101-abcd", "rating": "helpful", "fast": True}), (200, {"rated": False}))
        self.assertEqual(self.req("POST", "/api/learned", {"action": "sing"})[0], 400)
        self.assertEqual(self.req("POST", "/api/learned", {"action": "show"}, token=False)[0], 401)
        self.assertEqual(self.req("POST", "/api/learned", {"action": "forget_all"})[1]["recent"]["answers"], 0)


if __name__ == "__main__":
    unittest.main()
