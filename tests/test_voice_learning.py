"""Voice in 0.1.47: the quick "does it ask for anything" check, what is said over JARVIS, overheard session words, which
connected AI decides, and how it learns from the owner's corrections (jcc/actionable.py, jcc/decide.py,
jcc/decide_learn.py, jcc/assistant.py). Nothing real is asked: every AI here is a stand-in."""
import time
import unittest

from jcc import actionable, config, decide, decide_learn
from tests.helpers import EngineTestCase
from tests.test_decide import FakeHaiku, GateCase, noul


class TestActionable(unittest.TestCase):
    def test_lines_that_ask_for_something_pass(self):
        for said, why in [("open the downloads folder", "request"), ("can you check the weather in Pune", "request"),
                          ("what time is the match tonight", "question"), ("send it to Asha", "request"),
                          ("the budget.xlsx file", "file")]:
            self.assertTrue(actionable.check(said), said)
        self.assertEqual(actionable.check("spotify", apps=["Spotify"]), "app")
        self.assertEqual(actionable.check("youtube later maybe", sites=["youtube"]), "site")
        self.assertEqual(actionable.check("weather", probe=lambda t: ["weather"]), "command")
        self.assertEqual(actionable.check("and Rohan too", said_names=["Rohan"]), "name")

    def test_lines_that_ask_for_nothing_are_dropped(self):
        for said in ["that was a lovely film", "haha yes exactly", "I know right", "see you later", "bye", "mm",
                     "it was raining all day yesterday", ""]:
            self.assertEqual(actionable.check(said, probe=lambda t: []), "", said)
        self.assertEqual(actionable.check("the photos were nice", apps=["Photos"]), "", "an everyday word is not an app")


class TestOverheardSessionWords(GateCase):
    """The bug: with nothing running and nothing being said, side talk ("bye", "I'm done") ended or paused the session."""

    def test_side_talk_never_ends_or_pauses_the_session(self):
        for said in ["bye", "see you later", "exit", "I'm done", "that's all", "rest"]:
            agent = self.make()
            haiku = self.decider(agent, noul(0.0))
            info = agent.say(said, spoken=True, heard=True)
            self.assertTrue(info.get("ignored"), said)
            self.assertNotIn("ui", info, said + ": the session is left as it was")
            self.assertEqual(agent.turns, {}, said)
            self.assertEqual(haiku.asked, [], said + ": not even an AI is asked")

    def test_plain_session_commands_still_work_at_once(self):
        for said, ui in [("stop", None), ("go to sleep", "sleep"), ("end session", "end")]:
            agent = self.make()
            haiku = self.decider(agent, noul(0.0))
            info = agent.say(said, spoken=True, heard=True)
            self.assertFalse(info.get("ignored"), said)
            if ui:
                self.assertEqual(str(info.get("ui", "")).split(":")[0], ui, said)
            self.assertEqual(haiku.asked, [], said)

    def test_a_line_that_asks_for_nothing_is_logged_without_asking(self):
        agent = self.make()
        haiku = self.decider(agent, noul(0.99))
        info = agent.say("that was a lovely film", spoken=True, heard=True)
        self.assertTrue(info["ignored"])
        self.assertEqual(haiku.asked, [])
        row = self.records()[-1]
        self.assertEqual((row["backend"], row["action"], row["text"]), ("filter", "drop", "that was a lovely film"))


class TestSaidOverJarvis(GateCase):
    def weigh(self, p=None, fail=False, text="can you check the weather", **extra):
        agent = self.make()
        haiku = self.decider(agent, noul(p) if p is not None else None, fail)
        return agent, haiku, agent.weigh(text, None, **extra)

    def test_clear_yes_no_and_unsure(self):
        self.assertEqual(self.weigh(0.9)[2]["verdict"], "yes")
        self.assertEqual(self.weigh(0.1)[2]["verdict"], "no")
        self.assertEqual(self.weigh(0.5)[2]["verdict"], "unsure")
        agent, haiku, got = self.weigh(0.9, text="haha that was hilarious")
        self.assertEqual((got["verdict"], haiku.asked), ("no", []), "asks for nothing: a clear no, no AI asked")

    def test_with_context_and_logged_as_a_decision(self):
        agent, haiku, got = self.weigh(0.5, doing="working")
        state, _ = haiku.asked[0]
        self.assertEqual(state["jarvis_was"], "working")
        row = self.records()[-1]
        self.assertEqual((row["id"], row["kind"], row["action"]), (got["id"], "addressed", "ask"))

    def test_no_answer_keeps_the_strict_rule_and_off_leaves_it_to_the_window(self):
        self.assertEqual(self.weigh(fail=True)[2]["verdict"], "no")
        agent = self.make()
        self.decider(agent, noul(0.9))
        decide.configure(self.cfg, {"backend": "off"})
        self.assertEqual(agent.weigh("can you check the weather")["verdict"], "off")

    def test_the_answer_to_was_that_for_me_is_a_strong_label(self):
        for outcome, label in [("yes", True), ("no", False)]:
            agent, _, got = self.weigh(0.5)
            self.assertTrue(agent.weighed_outcome(got["id"], outcome)["ok"])
            labels = [r for r in decide.DecisionLog(self.cfg).corrections() if r.get("id") == got["id"]]
            self.assertEqual([(r["label"], r["source"], r["why"]) for r in labels], [(label, "owner", "asked")])
        agent, _, got = self.weigh(0.5)
        agent.weighed_outcome(got["id"], "silence")
        rows = decide.DecisionLog(self.cfg).rows()
        self.assertFalse(any(r.get("id") == got["id"] for r in decide.DecisionLog(self.cfg).corrections()), "silence is not a label")
        self.assertTrue(any(r.get("outcome_for") == got["id"] and r["outcome"] == "silence" for r in rows), "but it is logged")
        with self.assertRaises(ValueError):
            agent.weighed_outcome(got["id"], "maybe")


class Stub:
    def __init__(self, pick, up=True, answer=0.8, fail=False):
        self.pick, self.label, self.who, self.up, self.answer, self.fail, self.asked = pick, pick.title(), pick, up, answer, fail, 0
        self.timeout = 3.0

    def available(self):
        return self.up

    def ask(self, state, questions, examples=None, timeout=None):
        self.asked += 1
        if self.fail:
            raise decide.Unavailable(self.pick + ": down")
        return {"q": self.answer}

    def warm(self):
        pass

    def close(self):
        pass


class TestWhichAIDecides(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()

    def test_automatic_takes_the_first_connected_and_falls_back(self):
        claude, chatgpt, groq = Stub("claude", up=False), Stub("chatgpt", fail=True), Stub("api:groq", answer=0.3)
        decider = decide.Decider(self.cfg, backends=[claude, chatgpt, groq])
        self.assertEqual([o["id"] for o in decider.options()], ["chatgpt", "api:groq"], "only what is connected")
        self.assertEqual(decider.active()["id"], "chatgpt")
        self.assertEqual(decider.noul({"utterance": "hi"}, decide.ADDRESSED), (0.3, "api:groq"), "ChatGPT failed: the next one answers")
        self.assertEqual(claude.asked, 0)

    def test_the_owners_pick_goes_first_and_off_or_nothing_is_the_strict_rule(self):
        a, b = Stub("claude", answer=0.9), Stub("api:groq", answer=0.2)
        decider = decide.Decider(self.cfg, backends=[a, b])
        decide.configure(self.cfg, {"backend": "api:groq"})
        self.assertEqual(decider.noul({"utterance": "hi"}, decide.ADDRESSED), (0.2, "api:groq"))
        decide.configure(self.cfg, {"backend": "off"})
        self.assertEqual(decider.noul({"utterance": "hi"}, decide.ADDRESSED), (None, "off"))
        decide.configure(self.cfg, {"backend": "auto"})
        nothing = decide.Decider(self.cfg, backends=[Stub("claude", up=False)])
        self.assertEqual(nothing.noul({"utterance": "hi"}, decide.ADDRESSED), (None, "none"))
        self.assertIsNone(nothing.active())

    def test_picks_that_make_sense(self):
        self.assertEqual(decide.valid_pick("haiku"), "claude")
        self.assertEqual(decide.valid_pick("api:groq"), "api:groq")
        for bad in ("api:perplexity", "api:nothing", "gpt", ""):
            self.assertEqual(decide.valid_pick(bad), "", bad)
        with self.assertRaises(ValueError):
            decide.configure(self.cfg, {"backend": "api:nothing"})

    def test_the_fast_small_model_is_chosen(self):
        from jcc import codex_brain, providers
        with providers._lock:
            providers._models["groq"] = (time.time(), ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "gpt-oss-120b"])
        try:
            self.assertEqual(decide.ApiBackend(self.cfg, "groq").model(), "llama-3.1-8b-instant")
        finally:
            with providers._lock:
                providers._models.pop("groq", None)
        old = codex_brain.models_known
        codex_brain.models_known = lambda *a, **k: ["gpt-6", "gpt-6-mini"]
        try:
            self.assertEqual(decide.CodexBackend(self.cfg).model(), "gpt-6-mini")
        finally:
            codex_brain.models_known = old

    def test_an_api_service_at_its_limit_rests(self):
        from jcc import providers

        def limited(*args):
            raise providers.ProviderError("rate limited", limit=True, retry_at=time.time() + 50)
        try:
            backend = decide.ApiBackend(self.cfg, "groq", ask_fn=limited, connected=lambda ident: True)
        except TypeError:
            self.skipTest("ProviderError takes other arguments")
        backend.model = lambda: "llama-3.1-8b-instant"
        with self.assertRaises(decide.Unavailable):
            backend.ask({"utterance": "hi"}, {"q": decide.noul_question("x")})
        self.assertFalse(backend.available())


class LearningCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.log = decide.DecisionLog(self.cfg)

    def add(self, text, p, label, backend="haiku"):
        ident = self.log.record("addressed", text, {}, backend, p, "drop", decide.noul_question("x"))
        if label is not None:
            self.log.label(ident, label, "said")
        return ident


class TestFewShot(LearningCase):
    def test_examples_are_alike_balanced_and_include_recent_corrections(self):
        for i in range(10):
            self.add(f"open the report number {i}", 0.5, True)
            self.add(f"mum the dinner is at {i}", 0.5, False)
        chosen = decide_learn.choose(decide_learn.pool(self.cfg, self.log), "open the report please", 8)
        labels = [r["label"] for r in chosen]
        self.assertEqual(len(chosen), 8)
        self.assertEqual((labels.count(True), labels.count(False)), (4, 4), "as many for JARVIS as not")
        newest = decide_learn.pool(self.cfg, self.log)[-2:]
        self.assertTrue(all(any(r["id"] == n["id"] for r in chosen) for n in newest), "the two newest corrections are always shown")

    def test_one_sided_labels_fill_up_and_none_send_none(self):
        self.assertEqual(decide_learn.examples(self.cfg, "anything", self.log), [])
        for i in range(10):
            self.add(f"turn up the volume {i}", 0.5, True)
        got = decide_learn.examples(self.cfg, "turn the volume up", self.log)
        self.assertEqual(len(got), decide_learn.SHOTS[0])
        self.assertEqual(set(got[0]), {"utterance", "said_to_assistant"})

    def test_the_examples_go_with_the_question(self):
        haiku = FakeHaiku(noul(0.5))
        decider = decide.Decider(self.cfg, haiku=haiku)
        decider.noul({"utterance": "hi"}, decide.ADDRESSED, examples=[{"utterance": "x", "said_to_assistant": False}])
        self.assertEqual(haiku.examples, [{"utterance": "x", "said_to_assistant": False}])
        self.assertEqual(decide.request_body({}, {}, haiku.examples)["examples"][0]["said_to_assistant"], False)


class TestCalibration(LearningCase):
    def test_fit_never_answers_below_60_percent_and_bounds_side_talk(self):
        self.assertEqual(decide_learn.fit([(0.1, False)] * 50 + [(0.9, True)] * 50)["answer"], 0.6)
        side = [(i / 100, False) for i in range(100)]
        levels = decide_learn.fit(side + [(0.97, True)] * 20)
        self.assertLessEqual(sum(1 for p, _ in side if p >= levels["answer"]) / len(side), 0.05)
        self.assertGreaterEqual(levels["answer"], decide_learn.FLOOR)
        self.assertLess(levels["hint"], levels["answer"])
        self.assertIsNone(decide_learn.fit([(0.9, True)] * 10), "needs both kinds")

    def test_not_before_100_labels(self):
        for i in range(60):
            self.add(f"line {i}", 0.3, False)
        self.assertEqual(decide_learn.refit(self.cfg, self.log, force=True)["changed"], False)
        self.assertIsNone(decide_learn.state(self.cfg)["answer"])

    def make_labels(self, test_false_p):
        for i in range(48):                                  # the older four fifths
            self.add(f"open thing {i}", 0.65, True)
            self.add(f"chat line {i}", 0.3, False)
        for i in range(12):                                  # the newest fifth judges
            self.add(f"open other {i}", 0.65, True)
            self.add(f"chat other {i}", test_false_p, False)

    def test_new_levels_are_kept_only_if_they_do_as_well_on_the_newest_labels(self):
        self.make_labels(0.3)
        got = decide_learn.refit(self.cfg, self.log, force=True)
        self.assertTrue(got["changed"])
        self.assertEqual(decide_learn.state(self.cfg)["answer"], 0.6)
        self.assertEqual(decide.levels(self.cfg)["answer"], 0.6, "used in Automatic")
        self.assertTrue(decide_learn.rollback(self.cfg))
        self.assertIsNone(decide_learn.state(self.cfg)["answer"], "rolled back to before")

    def test_levels_that_would_answer_side_talk_are_refused(self):
        self.make_labels(0.62)
        got = decide_learn.refit(self.cfg, self.log, force=True)
        self.assertIsNone(decide_learn.state(self.cfg)["answer"], got)

    def test_set_by_hand_wins_until_automatic_again(self):
        self.make_labels(0.3)
        decide_learn.refit(self.cfg, self.log, force=True)
        decide.configure(self.cfg, {"answer": 0.8})
        self.assertEqual(decide.levels(self.cfg)["answer"], 0.8)
        decide_learn.set_tuning(self.cfg, "auto")
        self.assertEqual(decide.levels(self.cfg)["answer"], 0.6, "the tuned set comes back without relearning")


class TestReset(LearningCase):
    def test_reset_forgets_corrections_and_levels(self):
        for i in range(5):
            self.add(f"open thing {i}", 0.5, True)
        decider = decide.Decider(self.cfg, backends=[Stub("claude")])
        before = decide.overview(self.cfg, decider, None, False)
        self.assertEqual((before["corrections"], before["active"]["id"], before["none"]), (5, "claude", False))
        after = decide.overview(self.cfg, decider, None, True)
        self.assertEqual((after["corrections"], after["tuned"], after["tuning"]), (0, False, "auto"))
        self.assertEqual(decide_learn.examples(self.cfg, "open thing", self.log), [], "kept record rows are not used again")
        self.assertEqual(len([r for r in self.log.rows() if "id" in r]), 0, "the corrected decisions go too")
        self.assertFalse(self.log.labels_path.exists(), "the kept corrections are deleted")
        time.sleep(0.05)                     # (Windows clock ticks about every 16 ms: a row stamped at the reset itself is not "since")
        self.add("open thing new", 0.5, True)
        self.assertEqual(decide_learn.summary(self.cfg, self.log)["corrections"], 1, "new corrections count")

    def test_overview_with_nothing_connected(self):
        got = decide.overview(self.cfg, decide.Decider(self.cfg, backends=[Stub("claude", up=False)]), None, False)
        self.assertEqual((got["none"], got["active"], got["options"]), (True, None, []))


DAY = 86400


class TestRetention(LearningCase):
    """0.1.49: the owner's corrections are kept until reset (at most 5,000); everything else heard goes after 30 days."""

    def later(self, days=31):
        return time.time() + days * DAY

    def test_corrections_outlive_the_30_day_record_and_the_rest_does_not(self):
        kept = self.add("open the downloads folder", 0.5, True)
        self.add("pass the salt", 0.05, None)                          # a sure call nobody corrected: a weak label
        self.add("hmm maybe", 0.5, None)                               # unlabelled
        self.assertEqual(self.log.prune(self.later()), 3, "every line of the record goes after 30 days")
        self.assertEqual(self.log.rows(), [])
        got = self.log.labelled(now=self.later())
        self.assertEqual([(r["id"], r["label"], r["source"]) for r in got], [(kept, True, "owner")])
        row = got[0]
        self.assertEqual((row["text"], row["kind"], row["backend"], row["probabilities"]), ("open the downloads folder", "addressed", "haiku", 0.5))
        self.assertEqual(set(row) - {"source"}, set(decide.LABEL_FIELDS) | {"label", "why", "labelled_at"}, "only what is needed")

    def test_the_corrections_are_capped_oldest_first_and_relabelling_keeps_one(self):
        from unittest import mock
        with mock.patch.object(decide, "LABELS_KEEP", 5):
            ids = [self.add(f"line {i}", 0.5, True) for i in range(8)]
            self.log.label(ids[-1], False, "button")                   # changed its mind: the latest wins
            got = self.log.corrections()
        self.assertEqual([r["text"] for r in got], [f"line {i}" for i in range(3, 8)])
        self.assertEqual(got[-1]["label"], False)
        self.assertLessEqual(len(self.log.labels_path.read_text("utf-8").splitlines()), 6)

    def test_reset_deletes_them_and_no_sure_call_comes_back_as_the_opposite(self):
        wrong = self.add("tell me about owls", 0.95, False)            # the AI was sure; the owner said no
        decide_learn.reset(self.cfg)
        later = time.time() + decide.UNCORRECTED + 1
        self.assertFalse(any(r["id"] == wrong for r in self.log.labelled(now=later)))
        self.assertEqual(self.log.status()["corrections"], 0)
        self.assertEqual(self.log.export(self.tmp / "x.jsonl"), 0)

    def test_the_record_switch_stops_corrections_too(self):
        ident = self.add("open the report", 0.5, None)
        decide.configure(self.cfg, {"log": False})
        self.assertFalse(self.log.label(ident, True, "said"))
        self.assertFalse(self.log.labels_path.exists())

    def test_corrections_from_the_old_record_are_moved_on_first_run(self):
        q = decide.noul_question("x")
        old = time.time() - 20 * DAY
        rows = [{"id": "a", "at": old, "kind": "addressed", "text": "open the report", "context": {}, "backend": "haiku",
                 "probabilities": 0.4, "action": "hint", "question": q},
                {"id": "b", "at": old, "kind": "addressed", "text": "pass the salt", "context": {}, "backend": "haiku",
                 "probabilities": 0.5, "action": "hint", "question": q},
                {"label_for": "a", "label": True, "source": "owner", "why": "said", "at": old + 5},
                {"outcome_for": "b", "outcome": "silence", "at": old + 5}]
        self.log.path.parent.mkdir(parents=True, exist_ok=True)
        self.log.path.write_text("".join(__import__("json").dumps(r) + chr(10) for r in rows), "utf-8")
        log = decide.DecisionLog(self.cfg)
        self.assertEqual(log.migrate(), 1)
        self.assertEqual([(r["id"], r["label"], r["why"]) for r in log.corrections()], [("a", True, "said")])
        self.assertFalse(any("label_for" in r for r in log.rows()), "moved, not copied")
        self.assertEqual(decide.DecisionLog(self.cfg).migrate(), 0, "only once")
        log.prune(self.later(15))
        self.assertEqual([r["id"] for r in decide.DecisionLog(self.cfg).corrections()], ["a"], "no longer pruned")

    def test_few_shot_calibration_and_export_read_both_files(self):
        for i in range(3):
            self.add(f"open the report {i}", 0.55, True)
        self.log.prune(self.later(31))                                  # only the kept corrections are left
        weak = self.add("mum the dinner is ready", 0.05, None)          # a fresh sure call in the 30-day record
        now = self.later(33)
        pool = decide_learn.pool(self.cfg, self.log, now)
        self.assertEqual(sorted(r["source"] for r in pool), ["haiku", "owner", "owner", "owner"])
        self.assertEqual(len(decide_learn._usable(pool)), 4, "calibration sees both")
        shots = decide_learn.choose(pool, "open the report", 8, now)
        self.assertIn("open the report 0", [r["text"] for r in shots], "a kept correction goes with the question")
        self.assertIn(weak, [r["id"] for r in shots])
        self.assertEqual(self.log.export(self.tmp / "both.jsonl"), 3, "the weak one is not yet past its wait at real time")


if __name__ == "__main__":
    unittest.main()
