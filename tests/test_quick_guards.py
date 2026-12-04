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
