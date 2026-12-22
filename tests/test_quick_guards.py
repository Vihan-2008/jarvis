"""The quick router answers only what it is sure of. "Open it", "show me the weather", "what is 1984" and "nothing" said
in answer to JARVIS's own question go to the assistant, which knows what was meant."""
import json

from jcc import quick, reminders
from tests.helpers import EngineTestCase


class QuickGuards(EngineTestCase):
    def setUp(self):
        super().setUp()
        from jcc import config
        self.cfg = config.load()
        self.acted = []
        apps = quick.Apps(self.cfg, runner=lambda: json.dumps([
            {"Name": "Calculator", "AppID": "Microsoft.WindowsCalculator_8wekyb3d8bbwe!App"},
            {"Name": "Weather", "AppID": "Microsoft.BingWeather_8wekyb3d8bbwe!App"},
            {"Name": "One Commander", "AppID": "OneCommander"}]))
        self.quick = quick.Quick(self.cfg, apps, reminders.Reminders(self.cfg), lambda kind, value=None: self.acted.append((kind, value)))

    def test_pronouns_are_not_app_names(self):
        for said in ("open it", "open that one again", "open the other one", "launch this", "open them", "open the last one"):
            self.assertIsNone(self.quick.handle(said), said)
        self.assertEqual(self.acted, [])

    def test_show_me_the_weather_is_a_question(self):
        for said in ("show me the weather", "show me my calendar", "show me today's news", "show me the time"):
            self.assertIsNone(self.quick.handle(said), said)
        self.assertEqual(self.acted, [])
        self.assertIsNotNone(self.quick.handle("open weather"), "the Weather app itself still opens")

    def test_a_named_app_still_opens(self):
        self.assertEqual(self.quick.handle("open calculator").say, "Opening Calculator.")

    def test_a_bare_number_is_not_a_sum(self):
        self.assertIsNone(self.quick.handle("what is 1984"))
        self.assertIn("4", self.quick.handle("what is 2 plus 2").say)

    def test_nothing_answers_a_question(self):
        self.assertIsNotNone(self.quick.handle("never mind"), "on its own, it stops what is going on")
        for said in ("nothing", "never mind", "that's enough", "i'm done"):
            self.assertIsNone(self.quick.handle(said, asked=True), said)
        for said in ("stop", "goodbye", "go to sleep", "end session"):
            self.assertIsNotNone(self.quick.handle(said, asked=True), f"{said}: the plain words still steer the session")

    def test_an_app_whose_name_has_one_in_it_still_opens(self):
        self.assertEqual(self.quick.handle("open one commander").say, "Opening One Commander.")

    def test_the_sum_alone_is_answered(self):
        for said, answer in (("2+2", "4"), ("2+2*2", "6"), ("18% of 240", "43.2"), ("1,250 * 3", "3,750"), ("what is 12 / 0", "divided by zero")):
            self.assertIn(answer, self.quick.handle(said).say, said)
        for said in ("24/7", "12/25/2026", "2026-12-23", "555-1234", "+91 98765", "c++"):
            self.assertIsNone(self.quick.handle(said), f"{said} is not a sum")

    def test_a_timer_is_cancelled_and_listed_not_taken_for_a_new_one(self):
        self.quick.handle("set a timer for 10 minutes")
        self.assertIn("a timer in", self.quick.handle("what timers are running").say)
        self.assertEqual(self.quick.handle("cancel the timer").say, "Cancelled.")
        self.assertEqual(self.quick.handle("stop the timer").say, "There was nothing to cancel.")
        self.assertEqual(self.quick.handle("10 minute timer").say, "Timer set for 10 minutes.")

    def test_other_ways_to_say_it(self):
        self.quick.handle("set a timer for 1 hour")
        self.assertEqual(self.quick.handle("cancel timer").say, "Cancelled.")
        self.assertEqual(self.quick.handle("set a timer for 0 minutes").say, "A timer needs at least one second.")
        self.assertIn("is 12", self.quick.handle("what is the square root of 144").say)
        self.assertNotEqual(getattr(self.quick.handle("cancel the tea timer"), "say", ""), "Cancelled.", "a named one is not all of them")

    def test_cancelling_a_timer_keeps_the_reminders(self):
        self.quick.handle("remind me in 40 minutes to call dad")
        self.quick.handle("set a timer for 25 minutes")
        self.quick.handle("set a timer for 5 minutes called tea")
        self.assertIn("You have 2 timers", self.quick.handle("cancel the timer").say, "it asks which one")
        self.assertEqual(self.quick.handle("cancel the 25 minute timer").say, "Cancelled.")
        self.assertEqual(self.quick.handle("cancel the 10 minute timer").say, "There is no 10 minute timer.")
        self.assertEqual(self.quick.handle("cancel the tea timer").say, "Cancelled.")
        self.assertIn("call dad", self.quick.handle("what reminders do i have").say)
        self.assertEqual(self.quick.handle("cancel all timers").say, "There was nothing to cancel.")
        self.quick.handle("set a timer for 25 minutes")
        self.assertEqual(self.quick.handle("cancel all my timers and reminders").say, "Cancelled 2 timers and reminders.")
        self.assertEqual(self.quick.handle("set a timer for -5 minutes").say, "A timer needs at least one second.")
