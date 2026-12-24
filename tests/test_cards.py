"""The card (jcc/cards.py): answers about the screen, and email drafts that go out only when their owner says so.
Nothing here can reach a mail account: the app's own way to send is a stand-in, and so is every mail program."""
import threading
import types
import unittest
from unittest import mock

from jcc import cards, config, mailer, online, outlook, policy, quick
from jcc.cards import SENDING, SENT, UNSURE, WRITING, Cards
from jcc.glance import CARD, Glance
from tests.helpers import EngineTestCase
from tests.test_glance import Popup

TWO = [("online", "your connected account (asha@school.test)"), ("outlook:asha@work.test", "Outlook on this PC (asha@work.test)")]


class CardCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg, self.told, self.asked, self.now = config.load(), [], [], 100.0
        self.answer = {"sent": True, "address": "asha@school.test"}
        for where in ("jcc.mailer.open_draft", "jcc.mailer.press_send", "jcc.system.open_url"):
            patch = mock.patch(where, side_effect=AssertionError("no mail program is ever opened in a test"))
            patch.start()
            self.addCleanup(patch.stop)
        self.ways = list(TWO)
        for patch in (mock.patch("jcc.mailer.ways", side_effect=lambda *a, **k: list(self.ways)), mock.patch("jcc.mailer.apple_mail", return_value=False)):
            patch.start()
            self.addCleanup(patch.stop)
        self.cards = Cards(self.cfg, lambda k, **more: self.told.append((k, more)), titles=lambda: [], clock=lambda: self.now)
        self.cards.perform = self.perform

    def perform(self, tool, args, turn):
        self.asked.append((tool, dict(args)))
        if isinstance(self.answer, Exception):
            raise self.answer
        return dict(self.answer)

    def ready(self, **more):
        card = self.cards.draft("c", to="boss@work.test", subject="Out sick", body="I am sick today.", **more)
        return self.cards.edit(card["id"], {"way": "online"})


class TestAnswers(CardCase):
    def turn(self, **more):
        return types.SimpleNamespace(**{"chat": "c", "text": "what is this?", "looked": True, "worked": False, "carded": False, **more})

    def test_an_answer_about_the_screen_is_put_on_the_card_short_part_first(self):
        self.cards.finished(self.turn(), "done", "Queen to h7.\n\nThe knight protects it.\n\nThe king has no way out.")
        card = self.cards.view()
        self.assertEqual((card["question"], card["answer"], card["working"]), ("what is this?", "Queen to h7.", "The knight protects it.\n\nThe king has no way out."))

    def test_anything_else_is_not(self):
        for more, status, text in (({"looked": False}, "done", "x"), ({"worked": True}, "done", "x"), ({"carded": True}, "done", "x"), ({}, "failed", "x"), ({}, "done", " ")):
            self.cards.finished(self.turn(**more), status, text)
            self.assertIsNone(self.cards.view(), (more, status))

    def test_a_reply_that_is_all_list_is_all_working(self):
        self.assertEqual(cards.split("1. x = 7\n\n2. y = 3"), ("", "1. x = 7\n\n2. y = 3"))
        self.assertEqual(cards.split("Four."), ("Four.", ""))

    def test_secrets_on_the_screen_do_not_reach_the_card(self):
        self.cards.answer("c", "what is this key?", "It is sk-ant-api03-" + "a" * 60, "")
        self.assertNotIn("a" * 40, self.cards.view()["answer"])


class TestDrafts(CardCase):
    def test_who_it_goes_to_and_from_are_asked_for_and_never_guessed(self):
        card = self.cards.draft("c", subject="Out sick", body="I am sick.")
        self.assertEqual((card["to"], card["way"], card["missing"]), ("", "", "Add who it goes to."))
        card = self.cards.edit(card["id"], {"to": "boss"})
        self.assertEqual(card["missing"], "Check the address in To.")
        card = self.cards.edit(card["id"], {"to": "boss@work.test"})
        self.assertEqual(card["missing"], "Choose the account it goes from.")
        for fields in (None, {"to": "boss@work.test"}):
            with self.assertRaisesRegex(ValueError, "Choose the account"):
                self.cards.send(card["id"], fields)
        self.assertEqual(self.asked, [])

    def test_the_only_account_is_taken_and_a_named_one_is_found(self):
        self.ways = TWO[:1]
        self.assertEqual(self.cards.draft("c", to="a@b.test", body="x")["way"], "online")
        self.ways = list(TWO)
        with mock.patch("jcc.mailer.choose", return_value="outlook:asha@work.test"):
            self.assertEqual(self.cards.draft("d", using="my work one", to="a@b.test", body="x")["way"], "outlook:asha@work.test")
        with mock.patch("jcc.mailer.choose", return_value="none"):
            self.assertEqual(self.cards.draft("e", using="yahoo", to="a@b.test", body="x")["way"], "")

    def test_a_change_keeps_what_its_owner_typed(self):
        card = self.cards.draft("c", subject="Sick", body="Long words.")
        self.cards.edit(card["id"], {"to": "boss@work.test", "subject": "Off today"}, by="w")
        again = self.cards.draft("c", body="Short.")
        self.assertEqual((again["id"], again["to"], again["subject"], again["body"]), (card["id"], "boss@work.test", "Off today", "Short."))
        self.assertGreater(again["v"], card["v"])
        self.assertNotEqual(self.cards.draft("other", body="New.")["id"], card["id"], "another chat has a draft of its own")

    def test_an_answer_that_comes_over_a_draft_does_not_lose_it(self):
        card = self.cards.draft("c", subject="Sick", body="Long words.")
        self.cards.edit(card["id"], {"to": "boss@work.test"}, by="w")
        self.now += 5
        first = self.cards.answer("c", "what is this?", "A mug.")
        self.assertTrue(first["draft"], "its window can say that the draft is kept")
        self.cards.edit(card["id"], {"body": "Long words, and more."}, by="w")       # (typed just before the answer came)
        self.assertEqual(self.cards.view()["id"], first["id"], "typing brings nothing back")
        self.assertIsNone(self.cards.writing("c"), "\"send it\" is never about a draft that is out of sight")
        second = self.cards.answer("c", "and this?", "A book.")
        self.cards.close(second["id"])
        back = self.cards.view()
        self.assertEqual((back["id"], back["to"], back["body"]), (card["id"], "boss@work.test", "Long words, and more."))
        self.assertEqual(self.cards.shown_at, 100.0, "it does not come up by itself over other programs")
        self.cards.close(card["id"])
        self.assertIsNone(self.cards.view(), "discarded, it is gone")
        self.assertNotIn("draft", self.cards.answer("c", "what is this?", "A mug."))

    def test_an_address_line_stays_one_line(self):
        card = self.cards.draft("c", to="a@b.test\nBcc: spy@evil.test", subject="Hi\r\nBcc: spy@evil.test", body="x")
        self.assertNotIn("\n", card["to"] + card["subject"])
        self.assertEqual(card["missing"], "Check the address in To.")

    def test_an_account_that_is_no_choice_is_refused(self):
        card = self.ready()
        with self.assertRaisesRegex(ValueError, "not one of the choices"):
            self.cards.edit(card["id"], {"way": "account"})


class TestSending(CardCase):
    def test_what_goes_out_is_exactly_what_the_card_shows_and_once(self):
        card = self.ready()
        shown = {"to": "boss@work.test, hr@work.test", "cc": "me@home.test", "bcc": "", "subject": "Off <b>today</b>", "body": "Line one\nLine two", "way": "online"}
        self.cards.send(card["id"], shown, wait=True)
        self.assertEqual(len(self.asked), 1)
        tool, args = self.asked[0]
        self.assertEqual((tool, args["to"], args["cc"], args["subject"], args["body"], args["via"]),
                         ("send_email", "boss@work.test, hr@work.test", "me@home.test", "Off <b>today</b>", "Line one\nLine two", "online"))
        self.assertNotIn("bcc", args)
        self.assertEqual((self.cards.view()["state"], self.cards.view()["note"]), (SENT, "Sent from your connected account (asha@school.test)."))
        with self.assertRaisesRegex(ValueError, "already been dealt with"):
            self.cards.send(card["id"], shown)
        with self.assertRaisesRegex(ValueError, "no longer be changed"):
            self.cards.edit(card["id"], {"body": "x"})
        self.assertEqual(len(self.asked), 1)

    def test_two_presses_at_the_same_moment_send_one(self):
        card, gate, problems = self.ready(), threading.Event(), []

        def slow(tool, args, turn):
            gate.wait(5)
            return self.perform(tool, args, turn)
        self.cards.perform = slow

        def press():
            try:
                self.cards.send(card["id"], wait=True)
            except ValueError as problem:
                problems.append(str(problem))
        both = [threading.Thread(target=press) for _ in range(2)]
        for one in both:
            one.start()
        both[0].join(.3)
        self.assertEqual(self.cards.view()["state"], SENDING)
        self.cards.close(card["id"])
        self.assertIsNotNone(self.cards.view(), "not put away in the middle of being sent")
        with self.assertRaisesRegex(ValueError, "still being sent"):
            self.cards.draft("c", body="another")
        gate.set()
        for one in both:
            one.join(5)
        self.assertEqual((len(self.asked), len(problems)), (1, 1))

    def test_a_yes_to_older_words_does_not_send_the_newer_ones(self):
        card = self.ready()
        self.cards.edit(card["id"], {"body": "Something else."})
        with self.assertRaisesRegex(ValueError, "changed in the meantime"):
            self.cards.send(card["id"], v=card["v"], wait=True)
        self.assertEqual(self.asked, [])

    def test_a_refusal_keeps_the_draft_and_says_why(self):
        card, self.answer = self.ready(), {"sent": False, "problem": "the address does not exist"}
        got = self.cards.send(card["id"], wait=True)
        self.assertEqual((got["state"], got["body"]), (WRITING, "I am sick today."))
        self.assertIn("the address does not exist.", got["note"])
        self.assertNotRegex(got["note"], r"\.\.|Do not|Ask the user")
        self.assertIn("not sent", self.told[-1][1]["text"])

    def test_what_may_have_gone_is_never_offered_again(self):
        for answer in ({"sent": None, "report": "hm"}, OSError("the line dropped")):
            with self.subTest(answer=answer):
                card, self.answer = self.ready(), answer
                self.assertEqual(self.cards.send(card["id"], wait=True)["state"], UNSURE)
                with self.assertRaisesRegex(ValueError, "already been dealt with"):
                    self.cards.send(card["id"])
                self.cards.close(card["id"])

    def test_the_tools_can_send_nothing_but_the_card(self):
        self.ready()
        frozen = {name: "" for name in cards.FIELDS} | {"to": "boss@work.test", "subject": "s", "body": "b", "id": "x", "way": "online", "label": "l"}
        serve = self.cards._service(frozen)
        good = {"to": "boss@work.test", "subject": "s", "body": "b"}
        for tool, args in (("run_code", good), ("send_email", {**good, "to": "spy@evil.test"}), ("send_email", {**good, "bcc": "spy@evil.test"}), ("write_email", {**good, "body": "c"})):
            self.assertFalse(serve("gate", {"tool": tool, "args": args})["ok"], (tool, args))
        with self.assertRaises(ValueError):
            serve("do", {"permit": "made up"})
        permit = serve("gate", {"tool": "send_email", "args": good})["permit"]
        serve("do", {"permit": permit})
        with self.assertRaises(ValueError):
            serve("do", {"permit": permit})
        self.assertEqual(len(self.asked), 1)

    def test_what_the_report_says_decides(self):
        frozen = {"to": "a@b.test", "label": "Gmail"}
        for report, state in (("Sent to a@b.test from Gmail. Tell the user", SENT), ("Sent, but these addresses were refused: x", UNSURE), ("Send was pressed, but the window is open", UNSURE),
                              ("NOT confirmed. x", UNSURE), ("NOT sent. No.", WRITING), ("The mail app could not be opened, so the message was not written. Nothing was sent.", WRITING), ("", WRITING)):
            self.assertEqual(cards.outcome(report, frozen)[0], state, report)


class TestCopies(unittest.TestCase):
    """Cc and Bcc on every way out."""
    def test_links_requests_and_bridges_carry_them(self):
        link = mailer.gmail_link("a@b.test", "s", "b", "c@d.test", "e@f.test")
        self.assertRegex(link, r"&cc=c%40d\.test&bcc=e%40f\.test$")
        self.assertRegex(mailer.mailto("a@b.test", "s", "b", bcc="e@f.test"), r"&body=b&bcc=e%40f\.test$")
        self.assertNotIn("&to=", mailer.mailto("a@b.test", "s", "b", "c@d.test&to=evil"), "nothing in a copy adds to the link")
        asked = online.send_request("a@b.test", "s", "b", cc="c@d.test")
        self.assertIn("To: a@b.test\nCc: c@d.test\nSubject: s", asked)
        self.assertNotIn("Bcc", asked)
        self.assertNotIn("Cc", online.send_request("a@b.test", "s", "b"))


class TestSaid(CardCase):
    def test_only_plain_words_send_or_drop_it(self):
        self.ready()
        for words in ("send it", "yes send it", "okay, send it", "looks good, send it", "please send the email", "send it now", "send that"):
            self.assertEqual(self.cards.order(words), "send", words)
        for words in ("discard it", "discard the draft", "delete the email", "scrap that"):
            self.assertEqual(self.cards.order(words), "discard", words)
        for words in ("show me the draft", "bring back the email", "open my email draft", "show me the email again"):
            self.assertEqual(self.cards.order(words), "show", words)
        for words in ("show me my emails", "open my email from sam", "show me the email from my boss"):
            self.assertEqual(self.cards.order(words), "", words)
        for words in ("don't send it", "send it to mira", "send it tomorrow", "make it shorter and send it", "send", "cancel that", "did you send it", "delete that", "send it from my work account"):
            self.assertEqual(self.cards.order(words), "", words)

    def test_nothing_without_a_draft_in_this_chat(self):
        box = quick.Quick(self.cfg, types.SimpleNamespace(), None)
        done = []
        box.act, box.cards = lambda kind, value=None: done.append((kind, value)), self.cards
        box.chat = "c"
        self.assertIsNone(box._card("send it"))
        self.ready()
        box.chat = "other"
        self.assertIsNone(box._card("send it"))
        box.chat = ""
        self.assertIsNone(box._card("send it"))
        box.chat = "c"
        self.assertEqual(box._card("send it").say, "Sending it.")
        self.assertEqual(done, [("card", "send")])


class TestInSight(CardCase):
    """The card over other programs: up until it is put away or seen in JARVIS."""
    def setUp(self):
        super().setUp()
        self.sight = False
        self.agent = types.SimpleNamespace(popup=Popup(), lock=threading.RLock(), turns={}, pending={}, main_in_sight=lambda: self.sight,
                                           voice_showing=lambda: False, marks_on=lambda: True, cards=self.cards)
        self.glance = Glance(self.agent, clock=lambda: self.now, idle=lambda: 1.0)

    def test_it_is_up_until_it_is_put_away(self):
        self.assertFalse(self.glance.wanted())
        self.cards.answer("c", "q", "a")
        self.assertTrue(self.glance.wanted())
        self.now += 60
        self.assertTrue(self.glance.wanted(), "nobody is hurried")
        self.glance.dismiss()
        self.assertFalse(self.glance.wanted())
        self.now += 1
        self.cards.answer("c", "q2", "a2")
        self.assertTrue(self.glance.wanted(), "the next one is new")

    def test_seen_in_jarvis_itself_it_does_not_come_back(self):
        self.cards.answer("c", "q", "a")
        self.sight = True
        self.assertFalse(self.glance.wanted())
        self.sight = False
        self.assertFalse(self.glance.wanted())

    def test_an_answer_goes_by_itself_and_a_draft_does_not(self):
        self.cards.answer("c", "q", "a")
        self.now += CARD + 1
        self.assertFalse(self.glance.wanted())
        self.cards.draft("c", body="x")
        self.now += CARD + 1
        self.assertTrue(self.glance.wanted())

    def test_it_steps_aside_while_jarvis_presses_and_is_not_passed_through_after(self):
        self.cards.draft("c", body="x")
        self.now += 1
        self.glance.acted()
        self.assertFalse(self.glance.wanted())
        self.now += 1
        self.cards.answer("c", "q", "a")
        self.assertTrue(self.glance.wanted())
        self.assertFalse(self.glance.loose(), "its buttons can be pressed at once")

    def test_the_keyboard_goes_back_to_the_program_it_came_from(self):
        # (macOS does not give the keyboard back by itself: there the program its owner went to is given it too.)
        for kind, after in (("windows", [77]), ("mac", [77, 88])):
            front, focused = [77], []
            with self.subTest(kind), mock.patch("jcc.system.kind", return_value=kind), mock.patch("jcc.winctl.may_raise", return_value=True), \
                    mock.patch("jcc.winctl.foreground", side_effect=lambda: front[0]), mock.patch("jcc.winctl.exists", return_value=True), \
                    mock.patch("jcc.winctl.title_of", side_effect=lambda h: "JARVIS \u00b7 Listening" if h == 5 else "Essay - Word"), \
                    mock.patch("jcc.winctl.focus", side_effect=focused.append):
                self.glance.typing(True)
                front[0] = 5
                self.glance.typing(False)
                self.assertEqual(focused, [77])
                front[0] = 88
                self.glance.typing(False)
                self.assertEqual(focused, after, "its owner has gone to another program: that one has it, never the one before")

    def test_on_a_mac_a_window_lifted_by_a_press_on_the_capsule_was_not_looked_at(self):
        self.agent.shell = types.SimpleNamespace(brought=-1.0)
        with mock.patch.object(self.agent.popup, "shown", return_value=True, create=True), mock.patch("jcc.winctl.foreground", return_value=77), \
                mock.patch("jcc.winctl.may_raise", return_value=False), mock.patch("jcc.winctl.title_of", return_value="Essay - Pages"):
            self.assertFalse(self.glance.lifted(), "never on its own")
            self.glance.pressed()
            self.assertTrue(self.glance.lifted())
            self.now += 3
            self.assertFalse(self.glance.lifted(), "for a moment only")
            with mock.patch("jcc.system.kind", return_value="mac"):
                self.glance.typing(True)
                self.assertTrue(self.glance.lifted(), "for as long as its owner writes")
                self.agent.shell.brought = self.now
                self.assertFalse(self.glance.lifted(), "they opened JARVIS themselves")
                self.agent.shell.brought = -1.0
                self.glance.typing(False)
                self.assertFalse(self.glance.lifted())
            with mock.patch("jcc.system.kind", return_value="windows"):
                self.glance.typing(True)
                self.assertFalse(self.glance.lifted(), "a press on Windows lifts nothing")

    def test_on_a_mac_every_press_gives_the_keyboard_back(self):
        front, focused, allowed = [77], [], [True]
        with mock.patch("jcc.system.kind", return_value="mac"), mock.patch("jcc.winctl.foreground", side_effect=lambda: front[0]), mock.patch("jcc.winctl.exists", return_value=True), \
                mock.patch("jcc.winctl.may_raise", side_effect=lambda: allowed[0]), mock.patch("jcc.winctl.title_of", side_effect=lambda h: "JARVIS \u00b7 Listening" if h == 5 else "Essay - Pages"), \
                mock.patch("jcc.winctl.focus", side_effect=focused.append):
            self.glance.typing(False)
            self.assertEqual(focused, [77], "macOS names the program under the capsule while JARVIS has the keyboard; Yes was pressed, nothing typed")
            self.glance.typing(True)
            front[0] = 5
            self.glance.typing(False)
            self.assertEqual(focused, [77, 77])
            front[0] = 88
            self.glance.typing(False)
            self.assertEqual(focused, [77, 77, 88], "its owner has gone to another program: that one keeps it")
            self.agent.shell = types.SimpleNamespace(brought=self.now + 1)
            self.glance.typing(False)
            self.assertEqual(len(focused), 3, "JARVIS was opened from the capsule: nothing is put over it")
            self.agent.shell.brought = -100.0
            allowed[0] = False
            self.glance.typing(False)
            self.assertEqual(len(focused), 3, "macOS is never made to ask for a permission by a press")


class TestRules(unittest.TestCase):
    def test_a_draft_needs_no_question_and_sending_always_does(self):
        self.assertEqual(policy.decide("draft_email", {"body": "x"}, policy.Context()).verdict, "allow")
        self.assertEqual(policy.decide("show_answer", {"answer": "x"}, policy.Context()).verdict, "allow")
        self.assertEqual(policy.decide("send_email", {"to": "a@b.test", "subject": "s", "body": "b"}, policy.Context()).verdict, "confirm")
