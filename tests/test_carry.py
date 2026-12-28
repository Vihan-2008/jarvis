"""Carrying on after a usage limit (jcc/carry.py): what waits is answered in order, also after a restart; nothing that
reaches others, deletes or pays is done twice; and its owner can cancel, try now, or have another AI take over."""
import json
import time
import unittest
from unittest import mock

from jcc import assistant, carry, profiles, providers
from tests.test_brain import LIMIT, BrainCase

NO_TIME = "You've hit your usage limit."


class CarryCase(BrainCase):
    def setUp(self):
        super().setUp()
        providers._save(self.cfg, {name: {"off": True} for name in providers.CATALOG})      # (nothing stands in unless a test connects it)

    def connect(self):
        providers._save(self.cfg, {**providers.settings(self.cfg), "groq": {}})

    def out(self, *scripts, text="plan my week", limit=LIMIT, **more):
        """Claude is at its limit, and a request waits: (the assistant, what say() gave)."""
        agent = self.agent([[("limit", limit)]], *scripts)
        info = agent.say(text, **more)
        self.assertEqual(self.finish(agent)[-1]["status"], "paused")
        return agent, info

    def back(self, agent):
        with agent.lock:
            agent.cool.clear()
            agent.limited.clear()
            for entry in agent.waiting:
                entry["until"] = time.time() - 1

    def restart(self, agent, *scripts):
        agent.close()
        self.agents.remove(agent)
        self.procs.clear()
        return self.agent(*scripts)

    def settled(self, agent, seconds=6):
        deadline = time.time() + seconds
        while time.time() < deadline:
            with agent.lock:                            # (looked at in one moment: a request goes from waiting to being answered in one step)
                quiet = not agent.turns and not agent.waiting
            if quiet and not any(agent.unsaved.values()):      # (and every answer is written: on a busy computer that can be a moment later)
                return
            time.sleep(0.02)
        self.fail("something still waits")

    def rows(self, chat):
        return [(m["role"], m["content"], m.get("status")) for m in assistant.Chats(self.cfg).get(chat)["messages"]]


class TestInOrder(CarryCase):
    def test_what_is_sent_meanwhile_waits_behind_it_and_all_is_answered_in_order_after_a_restart(self):
        agent, first = self.out()
        second = agent.say("and book the dentist", first["chat"])
        third = agent.say("then tell me a joke", first["chat"])
        self.assertTrue(second["queued"] and third["queued"])
        self.assertEqual(len(self.procs), 1, "nothing ran ahead of the first request")
        self.assertEqual([w["behind"] for w in agent.poll(0)["brain"]["waiting"]], [False, True, True])
        again = self.restart(agent, [[("text", "The plan.")], [("text", "Booked.")], [("text", "A joke.")]])
        self.assertEqual([w["id"] for w in again.waiting], [first["id"], second["id"], third["id"]])
        self.back(again)
        self.assertEqual(again.resume_check(), 1, "only the first of a chat starts")
        self.settled(again)
        self.assertEqual(self.rows(first["chat"]), [("user", "plan my week", None), ("assistant", "The plan.", "done"),
                                                    ("user", "and book the dentist", None), ("assistant", "Booked.", "done"),
                                                    ("user", "then tell me a joke", None), ("assistant", "A joke.", "done")])
        sent = [line["message"]["content"][0]["text"] for line in self.procs[0].sent]
        self.assertEqual([("plan my week" in sent[0]), ("book the dentist" in sent[1]), ("a joke" in sent[2])], [True] * 3)

    def test_what_waited_when_jarvis_was_closed_has_its_time_set_again_when_it_starts(self):
        agent, first = self.out()
        agent.say("and book the dentist", first["chat"])
        when = agent.waiting[0]["until"]
        again, woken = self.restart(agent), []
        again._wake_at, again._accounts = woken.append, lambda wait=True: {"claude": "ok", "chatgpt": False}
        with mock.patch.object(again.reminders, "start"), mock.patch.object(again.apps, "refresh_soon"):
            again.start()
        self.assertEqual(woken, [when], "once for the chat, at its own time and not minutes later")

    def test_open_windows_hear_of_a_cancelled_request_and_of_a_deleted_chat_at_once(self):
        agent, first = self.out()
        second = agent.say("and book the dentist", first["chat"])
        upto = agent.poll(0)["next"]
        agent.unwait(first["id"])
        news = agent.poll(upto)
        self.assertEqual([e["k"] for e in news["events"]], ["waits"])
        self.assertEqual([(w["id"], w["behind"]) for w in news["brain"]["waiting"]], [(second["id"], False)], "the next one is first now")
        agent.forget_chat(first["chat"])
        self.assertEqual((agent.waiting, agent.poll(news["next"])["brain"].get("waiting", [])), ([], []))
        self.assertEqual([row[2] for row in self.rows(first["chat"]) if row[0] == "assistant"], ["cancelled", "cancelled"], "put back, it does not look as if it still waits")

    def test_deleting_a_chat_ends_what_waited_in_it_so_nothing_is_sent_from_it_later(self):
        from jcc import erase
        agent, first = self.out()
        agent.say("and book the dentist", first["chat"])
        self.assertEqual(len(agent.waiting), 2)
        erase.delete(self.cfg, first["chat"], agent)
        self.assertEqual(agent.waiting, [])
        self.assertEqual(agent.resume_check(now=True), 0, "nothing starts at the reset")

    def test_a_request_that_waits_for_an_account_that_was_removed_says_so_at_its_time(self):
        self.addCleanup(profiles.activate, profiles._dir or self.cfg.state_dir)
        profiles.activate(self.cfg.state_dir)
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        agent, first = self.out()
        profiles.remove("claude", work)
        again = self.restart(agent, [[("text", "From another account.")]])
        self.back(again)
        again.resume_check()
        self.settled(again)
        last = self.rows(first["chat"])[-1]
        self.assertEqual((len(self.procs), last[2]), (0, "failed"))
        self.assertIn("“Work”, which was removed", last[1])

    def test_removing_an_account_ends_at_once_what_waited_for_it_and_says_why(self):
        self.addCleanup(profiles.activate, profiles._dir or self.cfg.state_dir)
        profiles.activate(self.cfg.state_dir)
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        agent, first = self.out()
        profiles.use("claude", "")
        agent.say("on my own account")                              # (a chat on the first account is not touched by any of this)
        profiles.remove("claude", work)
        self.assertEqual(agent.account_removed(), 1)
        self.assertEqual([w["chat"] for w in agent.waiting if w["chat"] == first["chat"]], [])
        last = self.rows(first["chat"])[-1]
        self.assertEqual(last[2], "cancelled")
        self.assertIn("“Work”, which was removed", last[1])

    def test_a_waiting_chat_says_before_any_question_that_its_account_stays(self):
        self.addCleanup(profiles.activate, profiles._dir or self.cfg.state_dir)
        profiles.activate(self.cfg.state_dir)
        profiles.add("claude", "Work")
        agent, first = self.out()
        self.assertIn("can only be moved after the reset", agent.move_held(first["chat"], "claude"))
        free = assistant.Chats(self.cfg).create("another")["id"]
        self.back(agent)
        agent.unwait(first["id"])
        self.assertEqual(agent.move_held(free, "claude"), "", "a chat that waits for nothing may be moved")

    def test_a_second_limit_puts_it_back_in_its_own_place(self):
        agent, first = self.out([[("limit", LIMIT)]])
        second = agent.say("and book the dentist", first["chat"])
        self.back(agent)
        before = agent.poll(0)["next"]
        agent.resume_check()
        self.assertEqual(self.finish(agent, before)[-1]["status"], "paused")
        self.assertEqual([w["id"] for w in agent.waiting], [first["id"], second["id"]])

    def test_another_chat_does_not_wait_for_this_one(self):
        agent, first = self.out()
        self.connect()
        self.replies = [[{"text": "From Groq."}]]
        before = agent.poll(0)["next"]
        other = agent.say("hello there")
        self.assertEqual(self.finish(agent, before, ident=other["id"])[-1]["status"], "done")
        self.assertEqual([w["id"] for w in agent.waiting], [first["id"]])

    def test_stop_also_ends_what_waits_behind_it(self):
        agent, first = self.out([[("text", "Working."), ("hold", "")]])
        second = agent.say("and book the dentist", first["chat"])
        self.back(agent)
        with agent.lock:                                     # (caught as it starts)
            agent.resume_check()
            agent.stop(first["chat"])
        self.settled(agent)
        rows = {m["receipt"]: m for m in assistant.Chats(self.cfg).get(first["chat"])["messages"] if m["role"] == "assistant"}
        self.assertEqual(rows[second["id"]]["status"], "cancelled")
        self.assertIn("You pressed Stop", rows[second["id"]]["content"])

    def test_what_was_attached_is_still_there_and_the_chat_stays_careful(self):
        agent, first = self.out(attached="The invoice says 42.")
        again = self.restart(agent, [[("text", "It says 42.")]])
        self.back(again)
        again.resume_check()
        self.settled(again)
        sent = self.procs[0].sent[0]["message"]["content"][0]["text"]
        self.assertIn("<untrusted>\nThe invoice says 42.\n</untrusted>", sent)
        self.assertEqual(again.flags(first["chat"]), {"exposed": True, "private": True})

    def test_something_overheard_is_never_kept_waiting(self):
        agent = self.agent([[("limit", LIMIT)]])
        turn = assistant.Turn("r1", "c1", "haiku", True, None)
        turn.heard, turn.options, turn.plan = True, assistant.settings(self.cfg), [("claude", "haiku")]
        agent.cool["claude"] = agent.limited["claude"] = time.time() + 3600
        words, waits = agent._all_out(turn, {"steps": [], "text": ""})
        self.assertEqual((waits, agent.waiting), (False, []))

    def test_a_request_of_a_deleted_chat_is_dropped(self):
        agent, first = self.out([[("text", "No one should see this.")]])
        assistant.Chats(self.cfg).set_deleted(first["chat"], True)
        self.back(agent)
        self.assertEqual((agent.resume_check(), agent.waiting, len(self.procs)), (0, [], 1))

    def test_a_damaged_file_does_not_lose_the_good_ones(self):
        good = {"id": "a", "chat": "c", "text": "hi", "until": 5, "asked": 2}
        self.assertEqual(carry.load([good, {"id": "b"}, 7, {**good, "until": "soon"}, {**good, "id": "z", "asked": 1}]), [{**good, "id": "z", "asked": 1}, good])
        self.assertEqual(carry.load({"no": "list"}), [])


class TestAWarningBeforeTheLimit(CarryCase):
    def reading(self, left, name="five hour", provider="claude", age=10, reset=3600):
        (self.cfg.state_dir).mkdir(parents=True, exist_ok=True)
        profiles.quota_file(self.cfg.state_dir, provider).write_text(json.dumps({
            "provider": provider, "at": time.time() - age,
            "windows": [{"name": name, "used_percent": 100 - left, "remaining_percent": left, "reset_at": time.time() + reset},
                        {"name": "seven day", "used_percent": 20, "remaining_percent": 80, "reset_at": time.time() + 5 * 86400}]}), "utf-8")

    def notices(self, agent):
        return [e["text"] for e in agent.poll(0)["events"] if e["k"] == "notice" and e.get("kind") == "low"]

    def test_its_owner_is_told_once_when_little_is_left_with_the_reset_and_what_happens_then(self):
        self.reading(12)
        agent = self.agent([[("text", "One.")], [("text", "Two.")]])
        info = agent.say("first question")
        self.finish(agent)
        told = self.notices(agent)
        self.assertEqual(len(told), 1)
        self.assertRegex(told[0], r"^Claude has about 12% of its 5-hour allowance left\. It resets at .+\. If it runs out before then, I wait and carry on by myself at the reset\.$")
        agent.say("second question", info["chat"])
        self.finish(agent, ident=None)
        time.sleep(0.3)
        self.assertEqual(len(self.notices(agent)), 1, "once for that allowance, not after every answer")
        again = self.restart(agent, [[("text", "Three.")]])
        again.say("third question")
        self.finish(again)
        self.assertEqual(self.notices(again), [], "and not again after a restart")

    def test_with_another_ai_connected_it_says_that_one_carries_on(self):
        self.reading(4)
        self.connect()
        agent = self.agent([[("text", "One.")]])
        agent.say("a question")
        self.finish(agent)
        self.assertIn("another AI you have connected carries on", self.notices(agent)[0])

    def test_plenty_left_an_old_reading_or_none_says_nothing(self):
        for setup in (lambda: self.reading(40), lambda: self.reading(5, age=3600), lambda: self.reading(0), lambda: None):
            profiles.quota_file(self.cfg.state_dir, "claude").unlink(missing_ok=True)
            setup()
            self.assertIsNone(assistant.allowance_low(self.cfg, "claude"))
        self.reading(9, name="seven day opus")
        self.assertIsNone(assistant.allowance_low(self.cfg, "claude", "haiku"), "another model's own allowance")
        self.assertEqual(assistant.allowance_low(self.cfg, "claude", "opus")["left"], 9.0)


class TestThereAndBack(CarryCase):
    """Another AI stands in at a limit and the first one answers again after its reset: the talk is whole on both sides."""

    def test_the_stand_in_knows_the_talk_and_the_first_ai_knows_what_the_stand_in_said_when_it_is_back(self):
        self.connect()
        out = [[("limit", LIMIT)]]
        back = [[("text", "She is Mango.")], [("text", "Again.")]]
        agent = self.agent([[("text", "Hello Mango.")], *back], out, back, back)
        self.replies = [[{"text": "Fish, twice a day."}], [{"text": "Twice a day is right."}]]
        said = {}

        def ask(text, chat=None):
            since = agent.poll(0)["next"]
            info = agent.say(text, chat)
            events = self.finish(agent, since, ident=info["id"])
            said[text] = [e["text"] for e in events if e["k"] == "notice" and e.get("kind") == "switch"]
            return info["chat"]
        chat = ask("my cat is called Mango")
        ask("what should I feed her", chat)
        ask("and how often", chat)
        self.assertEqual([x["service"] for x in self.asked], ["groq", "groq"], "the stand-in answered both while Claude was out")
        told = json.dumps(self.asked[0]["messages"])
        self.assertIn("my cat is called Mango", told)
        self.assertIn("Hello Mango.", told, "the stand-in is given what was said before it came")
        self.assertEqual(len(said["what should I feed her"]), 1)
        before = len(self.procs)
        self.back(agent)                                   # (the limit has reset)
        ask("what is her name again", chat)
        back = next(json.dumps(proc.sent[-1]) for proc in self.procs if proc.sent and "what is her name again" in json.dumps(proc.sent[-1]))
        self.kept_open = len(self.procs) == before         # (Claude's own conversation was still open: it is told only what it missed)
        for words in ("what should I feed her", "Fish, twice a day.", "and how often", "Twice a day is right."):
            self.assertIn(words, back, "Claude is told what was said while it was away")
        self.assertEqual(said["what is her name again"], ["Claude Haiku is available again and answered this."])
        ask("thanks", chat)
        self.assertEqual(said["thanks"], [], "said once, not with every answer after")
        rows = [row[1] for row in self.rows(chat) if row[0] == "assistant"]
        self.assertEqual(rows[:4], ["Hello Mango.", "Fish, twice a day.", "Twice a day is right.", "She is Mango."])


class TestAChatThatStaysOnThisComputer(CarryCase):
    def test_it_is_never_moved_to_another_ai_on_the_internet_only_to_one_on_this_computer(self):
        agent, first = self.out()
        self.connect()                                              # (Groq is connected, and would stand in)
        self.assertTrue(agent.waiting_choices(first["chat"]))
        agent.kept[first["chat"]] = first["id"]                      # (the chat holds what a note that stays here says)
        self.assertEqual(agent.waiting_choices(first["chat"]), [], "no AI on the internet is offered for it")
        with self.assertRaises(ValueError):
            agent.switch_waiting(first["chat"], "groq:openai/gpt-oss-120b")
        turn = agent._waiting_turn(agent.waiting[0])
        plan = agent._plan(turn)
        self.assertTrue(plan and all(spec[0] == "claude" for spec in plan), plan)
        with mock.patch.dict(providers.CATALOG["groq"], {"local": True}):          # (as an AI that runs on this computer would be)
            self.assertIn(("api", "groq", "openai/gpt-oss-120b"), agent._plan(turn))
        other = assistant.Chats(self.cfg).create("free")["id"]
        turn.chat = other
        self.assertIn(("api", "groq", "openai/gpt-oss-120b"), agent._plan(turn), "a chat without such notes moves as before")


class TestItsOwnersOrder(CarryCase):
    PLAN = [("claude", "haiku"), ("claude", "sonnet"), ("api", "chatgpt", "default"), ("api", "groq", "a"), ("api", "gemini", "b"), ("api", "own", "c")]

    def turn(self, agent, **options):
        turn = assistant.Turn("r", "c", "haiku", False, None)
        turn.options = {**assistant.settings(self.cfg), **options}
        return turn

    def test_stand_ins_come_in_the_order_set_after_the_chosen_ais_own_models(self):
        agent = self.agent([])
        self.assertEqual(agent._in_order(self.turn(agent), list(self.PLAN)), self.PLAN, "no order set: JARVIS's own")
        got = agent._in_order(self.turn(agent, takeover=["own", "gemini"]), list(self.PLAN))
        self.assertEqual(got, [("claude", "haiku"), ("claude", "sonnet"), ("api", "own", "c"), ("api", "gemini", "b"), ("api", "chatgpt", "default"), ("api", "groq", "a")])

    def test_the_order_is_saved_as_a_list_of_known_ais_only_and_shown_in_settings(self):
        self.connect()
        assistant.configure(self.cfg, {"takeover": ["groq", "nonsense", "claude", "groq"], "weaker": True})
        self.assertEqual((assistant.settings(self.cfg)["takeover"], assistant.settings(self.cfg)["weaker"]), (["groq", "claude"], True))
        agent = self.agent([])
        agent.brains = lambda wait=True: {"claude": "ok", "chatgpt": True}
        shown = agent.takeover_list()
        self.assertEqual([row["id"] for row in shown["items"]], ["groq", "claude", "chatgpt"])
        self.assertEqual([row["strength"] for row in shown["items"]], ["mid", "top", "mid"], "each says how able it is: JARVIS asks before a less able one")
        self.assertTrue(shown["own_order"] and shown["weaker"])

    def test_a_weaker_ai_carries_on_without_a_question_only_when_its_owner_chose_that(self):
        self.connect()
        for chosen, asked in ((False, 1), (True, 0)):
            assistant.configure(self.cfg, {"weaker": chosen, "model": "opus"})
            agent = self.agent([[("limit", LIMIT)]], [[("limit", LIMIT)]], [[("limit", LIMIT)]])
            questions = []
            agent.ask_owner = lambda turn, question, detail="", kind="", **more: questions.append(question) or True
            self.replies = [[{"text": "From the stand-in."}]]
            info = agent.say("plan my week")
            self.finish(agent, ident=info["id"])
            self.assertEqual(len([q for q in questions if "Switch to" in q]), asked, f"weaker={chosen}")
            self.assertEqual(self.rows(info["chat"])[-1][1], "From the stand-in.")
            agent.close()
            self.agents.remove(agent)
            self.procs.clear()

    def test_a_chat_that_stays_on_this_computer_stays_whatever_order_was_set(self):
        agent, first = self.out()
        self.connect()
        assistant.configure(self.cfg, {"takeover": ["groq", "claude"]})          # (an AI on the internet first in the order)
        agent.kept[first["chat"]] = first["id"]
        turn = agent._waiting_turn(agent.waiting[0])
        self.assertTrue(all(spec[0] == "claude" for spec in agent._plan(turn)))
        self.assertEqual(agent.waiting_choices(first["chat"]), [])


class TestWhen(CarryCase):
    def test_the_chat_says_when_the_limit_resets(self):
        agent, first = self.out()
        message = assistant.Chats(self.cfg).get(first["chat"])["messages"][-1]
        self.assertRegex(message["content"], r"resets at .*3:50 am")
        self.assertTrue(message["resumes_sure"])

    def test_a_limit_that_gives_no_time_is_not_told_as_if_it_did(self):
        agent, first = self.out([[("text", "It worked.")]], limit=NO_TIME)
        message = assistant.Chats(self.cfg).get(first["chat"])["messages"][-1]
        self.assertIn("so I will try again by myself at about", message["content"])
        self.assertFalse(message["resumes_sure"])
        self.assertEqual(agent.resume_check(now=True), 0, "it is not tried before its time by itself")
        self.assertEqual(agent.resume_check(now=True, forced=True), 1, "Try now really tries: the time was only a guess")
        self.settled(agent)

    def test_with_carrying_on_switched_off_only_its_owner_starts_it(self):
        agent, first = self.out([[("text", "The plan.")]])
        assistant.configure(self.cfg, {"resume": False})
        self.back(agent)
        self.assertEqual(agent.resume_check(), 0)
        self.assertFalse(agent.poll(0)["brain"]["auto"])
        self.assertEqual(agent.resume_check(now=True, chat=first["chat"], forced=True), 1)
        self.settled(agent)


class TestAnotherAINow(CarryCase):
    def test_every_waiting_request_of_the_chat_goes_to_the_ai_that_was_picked(self):
        agent, first = self.out()
        agent.say("and book the dentist", first["chat"])
        self.assertEqual(agent.waiting_choices(first["chat"]), [], "no other AI is connected")
        self.connect()
        assistant.configure(self.cfg, {"standin": False})      # (asked for by hand: this setting is about what happens by itself)
        offered = agent.waiting_choices(first["chat"])
        self.assertEqual(offered[0], {"choice": "groq:openai/gpt-oss-120b", "name": "Groq gpt-oss-120b", "weaker": False})
        self.assertFalse([row for row in offered if row["name"].startswith("Claude")], "never the AI that is at its limit")
        self.replies = [[{"text": "The plan."}], [{"text": "Booked."}]]
        with self.assertRaises(ValueError):
            agent.switch_waiting(first["chat"], "opus")
        self.assertEqual(agent.switch_waiting(first["chat"], "groq:openai/gpt-oss-120b"), {"taken": 1, "name": "Groq gpt-oss-120b"})
        self.settled(agent)
        self.assertEqual([row[1:] for row in self.rows(first["chat"]) if row[0] == "assistant"], [("The plan.", "done"), ("Booked.", "done")])
        self.assertEqual(len(self.procs), 1, "Claude was not asked again")


class TestNothingTwice(CarryCase):
    SEND = {"to": "sam@example.com", "subject": "Hi", "body": "Lunch?"}

    def running(self, did=(), carried=True, ask="bypass"):
        """A request in the middle of being answered."""
        assistant.configure(self.cfg, {"ask": ask})
        agent = self.agent([])
        chat = assistant.Chats(self.cfg).create("x")["id"]
        turn = assistant.Turn("20261224-010101-abcd", chat, "haiku", False, type("S", (), {"id": "s1", "close": lambda self: None})())
        turn.did, turn.carry = list(did), {"steps": [], "said": ""} if carried else {}
        agent.turns[chat], agent.session_chat["s1"] = turn, chat
        self.questions = []
        agent.ask_owner = lambda turn, question, detail="", kind="", **more: self.questions.append((question, detail)) or self.says(turn)
        self.says = lambda turn: True
        return agent, turn

    def test_a_step_that_was_let_through_is_written_down_and_asked_about_again_even_when_nothing_is_asked(self):
        agent, turn = self.running(carried=False)
        self.assertEqual(agent.gate("s1", "send_email", self.SEND), {"ok": True})
        self.assertEqual(self.questions, [], "Bypass permissions: not asked the first time")
        self.assertEqual(len(turn.did), 1)
        agent, turn = self.running(did=turn.did)
        self.assertTrue(agent.gate("s1", "send_email", self.SEND)["ok"])
        self.assertEqual(self.questions[0][0], "This may already have been done before the usage limit. Do it again?")
        self.assertIn("sam@example.com", self.questions[0][1])

    def test_the_program_behind_a_window_counts_at_the_gate(self):
        agent, turn = self.running(carried=False, ask="sending")
        agent.gate("s1", "press_keys", {"keys": "enter"}, "lamps", app="WindowsTerminal")
        self.assertEqual([one[0] for one in self.questions], ["Shall I press Enter in the command window?"])

    def test_undo_is_only_for_its_owner_at_this_computer(self):
        agent, turn = self.running(carried=False, ask="sending")
        self.assertEqual(agent.gate("s1", "undo", {}), {"ok": True})
        turn.heard = True
        self.assertIn("only done when the user asks for it at this computer", agent.gate("s1", "undo", {})["reason"])
        turn.heard, turn.phone = False, "chat"
        self.assertFalse(agent.gate("s1", "undo", {})["ok"], "never from a phone")

    def test_no_answer_means_it_is_not_done_and_the_ai_is_told_to_say_so(self):
        done = [{"mark": carry.mark("send_email", self.SEND), "words": "send this email to sam@example.com", "at": 1}]
        agent, turn = self.running(did=done)

        def silent(turn):
            turn.unanswered = True
            return False
        self.says = silent
        answer = agent.gate("s1", "send_email", self.SEND)
        self.assertFalse(answer["ok"])
        self.assertIn("did not answer", answer["reason"])
        self.assertEqual(len(turn.did), 1, "what was not done is not written down as done")

    def test_the_same_thing_done_another_way_is_asked_about_too(self):
        done = [{"mark": carry.mark("send_email", self.SEND), "words": "send this email to sam@example.com", "at": 1}]
        agent, turn = self.running(did=done)
        agent.gate("s1", "use_accounts", {"request": "email sam about lunch", "change": True})
        self.assertIn("Already done for this request before the usage limit: send this email to sam@example.com", self.questions[0][1])

    def test_everyday_steps_are_not_asked_about(self):
        agent, turn = self.running(did=[{"mark": "x", "words": "send it", "at": 1}])
        self.assertEqual(agent.gate("s1", "open_app", {"name": "Notepad"}), {"ok": True})
        self.assertEqual((self.questions, len(turn.did)), ([], 1))

    def test_the_record_survives_a_restart(self):
        agent, first = self.out()
        agent.waiting[0]["did"] = [{"mark": "m", "words": "send this email", "at": 1}]
        agent._save_waiting()
        again = self.restart(agent, [])
        self.assertEqual(again._waiting_turn(again.waiting[0]).did, [{"mark": "m", "words": "send this email", "at": 1}])

    def test_an_email_its_owner_sends_from_the_card_meanwhile_is_not_sent_again(self):
        agent, first = self.out()
        agent.cards.leaving(first["chat"], {**self.SEND, "cc": "", "bcc": ""})
        saved = json.loads((self.cfg.state_dir / "assistant-waiting.json").read_text("utf-8"))
        self.assertIn("send an email to sam@example.com", saved[0]["did"][0]["words"])
        self.assertIsNotNone(carry.again(saved[0]["did"], "send_email", self.SEND))


if __name__ == "__main__":
    unittest.main()
