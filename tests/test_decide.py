"""Who JARVIS is talking to, and which quick action was meant (jcc/decide.py and its use in jcc/assistant.py).

Nothing here asks the real Claude Haiku: it is a stand-in."""
import io
import json
import time
import unittest

from jcc import assistant, config, decide
from tests.helpers import EngineTestCase
from tests.test_assistant_voice import AssistantCase
from tests.test_gui import GuiTestCase


class FakeHaiku:
    """Answers each question with what `reply(questions)` gives, or fails like a Haiku that cannot answer."""

    def __init__(self, reply=None, fail=False):
        self.reply, self.fail, self.asked, self.warmed = reply, fail, [], 0

    def ask(self, state, questions, examples=None, timeout=None):
        self.asked.append((state, questions))
        self.examples = examples
        if self.fail:
            raise decide.Unavailable("haiku: too slow")
        return self.reply(questions)

    def warm(self):
        self.warmed += 1

    def close(self):
        pass


def noul(p):
    return lambda questions: {"q": p}


def choice(probs):
    return lambda questions: {"q": {k: probs.get(k, 0.0) for k in questions["q"]["criteria"]}}


class FakeResponse(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *rest):
        return False


class TestDecider(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()

    def test_settings_default_to_automatic_and_refuse_what_makes_no_sense(self):
        self.assertEqual(decide.settings(self.cfg), {"backend": "auto", "log": True, "answer": 0.7, "hint": 0.4, "quiet": 0.25, "quick": 0.7})
        saved = decide.configure(self.cfg, {"backend": "off", "answer": 0.8})
        self.assertEqual((saved["backend"], saved["answer"]), ("off", 0.8))
        self.assertEqual(decide.settings(self.cfg)["backend"], "off")
        for bad in ({"backend": "gpt"}, {"backend": "kev"}, {"kev_url": "http://127.0.0.1:8009"}, {"answer": 1.0}, {"hint": True},
                    {"log": "yes"}, {"hint": 0.9}, {"colour": "red"}, []):
            with self.assertRaises(ValueError, msg=bad):
                decide.configure(self.cfg, bad)
        (self.cfg.state_dir / "decider.json").write_text('{"backend": "kev", "answer": 7, "hint": 0.5}', "utf-8")
        self.assertEqual(decide.settings(self.cfg)["backend"], "auto", "a broken or older file falls back to the defaults")

    def test_the_question_is_asked_in_system_one_shape(self):
        haiku = FakeHaiku(noul(0.4))
        decide.Decider(self.cfg, haiku=haiku).noul({"utterance": "what time is it"}, decide.ADDRESSED, decide.ADDRESSED_CRITERIA)
        state, questions = haiku.asked[0]
        self.assertEqual(decide.request_body(state, questions), {"state": {"utterance": "what time is it"}, "model": "kev-latest",
                         "questions": {"q": {"type": "noul", "instructions": decide.ADDRESSED, "criteria": decide.ADDRESSED_CRITERIA}}})

    def test_answers_that_make_no_sense_are_left_out(self):
        questions = {"a": decide.noul_question("x"), "b": decide.choice_question("y", {"one": "1", "two": "2"})}
        data = {"answers": {"a": {"noul": 1.4}, "b": {"probabilities": {"one": 0.6, "three": 0.4, "two": "x"}}}}
        self.assertEqual(decide.read_answers(questions, data), {"b": {"one": 0.6}})
        self.assertEqual(decide.read_answers(questions, {"answers": {"a": {"noul": True}}}), {})
        self.assertEqual(decide.read_answers(questions, "nonsense"), {})
        self.assertEqual(decide.parse_json_answer('```json\n{"answers": {}}\n```'), {"answers": {}})
        with self.assertRaises(decide.Unavailable):
            decide.parse_json_answer("I think it was for you.")

    def test_haiku_answers_and_a_failure_is_no_answer_not_an_error(self):
        haiku = FakeHaiku(noul(0.82))
        decider = decide.Decider(self.cfg, haiku=haiku)
        self.assertEqual(decider.noul({"utterance": "hi"}, decide.ADDRESSED), (0.82, "haiku"))
        haiku.fail = True
        self.assertEqual(decider.noul({"utterance": "hi"}, decide.ADDRESSED), (None, "none"))
        self.assertTrue(decider.problems and "too slow" in decider.problems[-1], "the error is noted for diagnostics")
        decide.configure(self.cfg, {"backend": "off"})
        self.assertEqual(decider.noul({"utterance": "hi"}, decide.ADDRESSED), (None, "off"))
        decider.warm()
        self.assertEqual(haiku.warmed, 0, "switched off: nothing is started")

    def test_a_slow_haiku_session_gives_up_and_throws_its_late_answer_away(self):
        import queue

        class Proc:
            def __init__(self):
                self.lines, self.sent = queue.Queue(), []
                self.stdin, self.stdout = self, self

            def write(self, text):
                self.sent.append(json.loads(text))

            def flush(self):
                pass

            def __iter__(self):
                while True:
                    line = self.lines.get()
                    if line is None:
                        return
                    yield line

            def poll(self):
                return None

            def kill(self):
                self.lines.put(None)

        proc = Proc()
        session = decide.HaikuSession(["claude"], {}, ".", popen=lambda *a, **kw: proc)
        started = time.time()
        with self.assertRaises(decide.Unavailable):
            session.ask("first", 0.2)
        self.assertLess(time.time() - started, 1.0)
        proc.lines.put(json.dumps({"type": "result", "result": "late answer"}) + "\n")
        proc.lines.put(json.dumps({"type": "result", "result": "second answer"}) + "\n")
        self.assertEqual(session.ask("second", 1.0), "second answer", "the answer to the abandoned question is not given to the next")
        session.close()

    def test_the_haiku_session_has_no_tools_and_does_not_think(self):
        started = []

        def popen(argv, **kw):
            started.append((argv, kw))
            raise OSError("not here")
        haiku = decide.HaikuBackend(self.cfg, exe="claude", popen=popen)
        with self.assertRaises(decide.Unavailable):
            haiku.ask({}, {"q": decide.noul_question("x")})
        argv, kw = started[0]
        self.assertEqual(argv[argv.index("--model") + 1], "claude-haiku-4-5")
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertIn("--no-session-persistence", argv)
        self.assertEqual(kw["env"]["MAX_THINKING_TOKENS"], "0")
        with self.assertRaises(decide.Unavailable):
            haiku.ask({}, {"q": decide.noul_question("x")})
        self.assertEqual(len(started), 1, "a Claude that cannot start is not tried again at every word")

class TestDecisionLog(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.log = decide.DecisionLog(self.cfg)

    def test_decisions_are_kept_here_labelled_later_and_exported(self):
        question = decide.noul_question(decide.ADDRESSED, decide.ADDRESSED_CRITERIA)
        said = self.log.record("addressed", "pass the salt please", {"jarvis_last_said": "Done.", "noisy": False}, "haiku", 0.2, "drop", question)
        right = self.log.record("addressed", "what's on today", {"noisy": False}, "haiku", 0.9, "answer", question)
        options = {"quick_weather": "Says the weather", "ai": "The AI"}
        picked = self.log.record("chooser", "weather in the story I read", {"matched_command": "weather"}, "haiku",
                                 {"quick_weather": 0.8, "ai": 0.2}, "quick_weather", decide.choice_question(decide.CHOOSER, options))
        self.log.record("addressed", "unlabelled", {}, "haiku", 0.5, "hint", question)
        self.log.label(said, True, "said")
        self.log.label(right, True, "x")
        self.log.label(right, False, "button")                 # the latest label wins
        self.log.label(picked, "ai", "pushback")
        target = self.tmp / "out" / "decisions.jsonl"
        self.assertEqual(self.log.export(target), 3)
        rows = [json.loads(line) for line in target.read_text("utf-8").splitlines()]
        self.assertEqual(rows[0], {"state": {"jarvis_last_said": "Done.", "noisy": False, "utterance": "pass the salt please"},
                                   "questions": {"addressed": {**question, "label": True}}})
        self.assertEqual(rows[1]["questions"]["addressed"]["label"], False)
        self.assertEqual(rows[2]["questions"]["chooser"]["label"], "ai")
        self.assertEqual(rows[2]["questions"]["chooser"]["type"], "choice")

    def test_haikus_sure_calls_become_weak_labels_once_nobody_corrected_them(self):
        question = decide.noul_question(decide.ADDRESSED, decide.ADDRESSED_CRITERIA)
        sure_no = self.log.record("addressed", "pass the salt", {}, "haiku", 0.05, "drop", question)
        sure_yes = self.log.record("addressed", "what's the time", {}, "haiku", 0.92, "answer", question)
        self.log.record("addressed", "maybe", {}, "haiku", 0.5, "hint", question)              # not sure: no label
        self.log.record("addressed", "no answer", {}, "none", None, "drop", question)          # nobody answered: no label
        options = {"quick_timer": "Sets a timer", "ai": "The AI"}
        self.log.record("chooser", "timer", {}, "haiku", {"quick_timer": 0.95, "ai": 0.05}, "quick_timer", decide.choice_question(decide.CHOOSER, options))
        self.assertEqual(self.log.labelled(), [], "a correction may still come: nothing yet")
        later = time.time() + decide.UNCORRECTED + 1
        got = {r["id"]: (r["label"], r["source"]) for r in self.log.labelled(now=later)}
        self.assertEqual(got, {sure_no: (False, "haiku"), sure_yes: (True, "haiku")}, "only confident gate calls; never the chooser")

    def test_the_owners_correction_beats_haikus_call(self):
        question = decide.noul_question(decide.ADDRESSED, decide.ADDRESSED_CRITERIA)
        wrong = self.log.record("addressed", "pass the salt", {}, "haiku", 0.9, "answer", question)
        self.log.label(wrong, False, "button")
        later = time.time() + decide.UNCORRECTED + 1
        self.assertEqual([(r["label"], r["source"]) for r in self.log.labelled(now=later)], [(False, "owner")])
        self.assertEqual(json.loads(self.log.labels_path.read_text("utf-8").splitlines()[-1])["source"], "owner")

    def test_status_counts_by_kind_source_and_label(self):
        question = decide.noul_question(decide.ADDRESSED, decide.ADDRESSED_CRITERIA)
        a = self.log.record("addressed", "one", {}, "haiku", 0.5, "hint", question)
        b = self.log.record("addressed", "two", {}, "haiku", 0.5, "hint", question)
        self.log.record("addressed", "three", {}, "haiku", 0.5, "hint", question)
        self.log.label(a, True, "said")
        self.log.label(b, False, "button")
        now = self.log.status()
        self.assertEqual((now["decisions"], now["logging"]), (3, True))
        self.assertEqual(now["labelled"], {"addressed": {"total": 2, "owner": 2, "haiku": 0, "labels": {"true": 1, "false": 1}}})

    def test_the_status_command_says_what_is_there(self):
        import contextlib
        from jcc import cli
        question = decide.noul_question(decide.ADDRESSED, decide.ADDRESSED_CRITERIA)
        self.log.label(self.log.record("addressed", "one", {}, "haiku", 0.5, "hint", question), True, "said")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.cmd_decisions("status", None), 0)
        self.assertIn("1 decisions from the last 30 days and 1 of your corrections kept on this PC.", out.getvalue())
        self.assertIn("Was it said to JARVIS: 1 labelled (1 by you, 0 from Haiku's sure calls). true: 1.", out.getvalue())
        self.assertNotIn("kev", out.getvalue().lower())

    def test_labels_that_do_not_fit_the_question_are_not_exported(self):
        question = decide.noul_question("x")
        ident = self.log.record("addressed", "hello", {}, "haiku", 0.5, "hint", question)
        self.log.label(ident, "maybe", "x")
        self.assertEqual(self.log.export(self.tmp / "none.jsonl"), 0)

    def test_old_decisions_are_pruned_after_thirty_days(self):
        now = time.time()
        old = {"id": "a", "at": now - 31 * 86400, "kind": "addressed", "text": "old"}
        new = {"id": "b", "at": now - 29 * 86400, "kind": "addressed", "text": "new"}
        self.log.path.parent.mkdir(parents=True, exist_ok=True)
        self.log.path.write_text("".join(json.dumps(r) + "\n" for r in (old, new)) + "not json\n", "utf-8")
        self.assertEqual(self.log.prune(now), 1)
        self.assertEqual([r["id"] for r in self.log.rows()], ["b"])

    def test_switched_off_nothing_is_written(self):
        decide.configure(self.cfg, {"log": False})
        self.assertEqual(self.log.record("addressed", "hello", {}, "haiku", 0.5, "hint", decide.noul_question("x")), "")
        self.assertFalse(self.log.path.exists())

    def test_keys_in_what_was_said_are_blanked_out(self):
        self.log.record("addressed", "my key is sk-ant-api03-" + "a" * 40, {}, "haiku", 0.1, "drop", decide.noul_question("x"))
        self.assertNotIn("a" * 40, self.log.path.read_text("utf-8"))


class GateCase(AssistantCase):
    def decider(self, agent, reply=None, fail=False):
        agent.decider = decide.Decider(self.cfg, haiku=FakeHaiku(reply, fail))
        return agent.decider.haiku

    def records(self):
        return [r for r in decide.DecisionLog(self.cfg).rows() if "id" in r]


class TestWhoWasItSaidTo(GateCase):
    def test_a_line_it_is_sure_was_for_it_is_answered(self):
        agent = self.make([[("text", "Owls can turn their heads a long way.")]])
        haiku = self.decider(agent, noul(0.9))
        info = agent.say("tell me something about owls", spoken=True, heard=True)
        self.assertEqual(self.finish(agent, ident=info["id"])[-1]["status"], "done")
        asked = self.procs[0].sent[0]["message"]["content"][0]["text"]
        self.assertFalse(asked.startswith("[heard]"), "judged to be for JARVIS: answered as if the name was said")
        state, questions = haiku.asked[0]
        self.assertEqual((state["utterance"], questions["q"]["type"]), ("tell me something about owls", "noul"))
        reply = assistant.Chats(self.cfg).get(info["chat"])["messages"][-1]
        self.assertTrue(reply["overheard"], "the reply offers Not for you")
        self.assertEqual(self.records()[-1]["action"], "answer")
        self.assertEqual(reply["decision"], self.records()[-1]["id"])

    def test_a_middling_line_only_shows_a_silent_hint(self):
        agent = self.make()
        self.decider(agent, noul(0.55))
        info = agent.say("tell me something about owls", spoken=True, heard=True)
        self.assertEqual((info["ignored"], info["id"]), (True, None))
        self.assertEqual(info["hint"], "Not sure that was for me. Start with “JARVIS” if it was.")
        self.assertEqual(assistant.Chats(self.cfg).list(), [], "nothing kept in a chat")
        self.assertEqual([e for e in agent.poll(0)["events"] if e["k"] in ("start", "text", "lead")], [], "nothing said")
        self.assertEqual(self.records()[-1]["action"], "hint")

    def test_a_line_it_is_not_sure_of_is_left_alone_in_silence(self):
        agent = self.make()
        self.decider(agent, noul(0.1))
        info = agent.say("no mum, I will call you back after dinner", spoken=True, heard=True)
        self.assertEqual((info["ignored"], info["hint"]), (True, ""))
        self.assertEqual(assistant.Chats(self.cfg).list(), [])
        self.assertEqual(self.procs, [], "no AI was asked")

    def test_with_no_answer_it_keeps_the_strict_rule(self):
        agent = self.make()
        self.decider(agent, fail=True)
        info = agent.say("what is the weather like", spoken=True, heard=True)
        self.assertEqual((info["ignored"], info["hint"]), (True, ""), "no decision: overheard talk without the name is ignored")
        self.assertEqual(self.procs, [])
        self.assertEqual((self.records()[-1]["backend"], self.records()[-1]["action"]), ("none", "drop"))

    def test_the_thresholds_are_the_owners(self):
        agent = self.make([[("text", "Sure.")]])
        self.decider(agent, noul(0.75))
        decide.configure(self.cfg, {"answer": 0.8, "hint": 0.3})
        self.assertTrue(agent.say("tell me something about owls", spoken=True, heard=True)["ignored"])
        decide.configure(self.cfg, {"answer": 0.7})
        info = agent.say("tell me something about owls", spoken=True, heard=True)
        self.assertFalse(info.get("ignored"))
        self.finish(agent, ident=info["id"])

    def test_lines_with_its_name_never_ask(self):
        agent = self.make([[("text", "Owls.")]])
        haiku = self.decider(agent, noul(0.0))
        info = agent.say("tell me something about owls", spoken=True)
        self.finish(agent, ident=info["id"])
        self.assertEqual(haiku.asked, [])

    def test_sending_or_deleting_on_an_overheard_line_still_asks_first(self):
        agent = self.make([[("text", "Was that for me?")]])
        self.decider(agent, noul(0.95))
        info = agent.say("delete the old photos folder", spoken=True, heard=True)
        self.finish(agent, ident=info["id"])
        self.assertTrue(self.procs[0].sent[0]["message"]["content"][0]["text"].startswith("[heard]"),
                        "however sure the decision, acting in the owner's name stays [heard]")
        self.assertIn("Never send, delete, buy, pay for or change anything on a [heard] message", assistant.SYSTEM)

    def test_stop_and_sleep_are_instant_whoever_says_them(self):
        agent = self.make()
        haiku = self.decider(agent, noul(0.0))
        info = agent.say("stop", spoken=True, heard=True)
        self.assertNotIn("ignored", info)
        self.assertEqual(haiku.asked, [])

    def test_switched_off_the_assistant_judges_for_itself(self):
        agent = self.make([[("text", "[not for me]")]])
        haiku = self.decider(agent, noul(0.9))
        decide.configure(self.cfg, {"backend": "off"})
        info = agent.say("pass me the salt please", spoken=True, heard=True)
        self.assertEqual(self.finish(agent, ident=info["id"])[-1]["status"], "ignored")
        self.assertTrue(self.procs[0].sent[0]["message"]["content"][0]["text"].startswith("[heard]"))
        self.assertEqual(haiku.asked, [])
        self.assertIn("When in doubt, stay silent ([not for me])", assistant.SYSTEM)


class TestTellingItWhenItWasWrong(GateCase):
    def test_that_wasnt_for_you_labels_the_answer_wrong(self):
        agent = self.make([[("text", "Owls are birds.")]])
        self.decider(agent, noul(0.9))
        info = agent.say("tell me something about owls", spoken=True, heard=True)
        self.finish(agent, ident=info["id"])
        said = agent.say("that wasn't for you", info["chat"], spoken=True)
        self.assertTrue(said.get("instant"))
        self.assertEqual(assistant.Chats(self.cfg).get(info["chat"])["messages"][-1]["content"], "Sorry. I'll stay out of it.")
        labels = decide.DecisionLog(self.cfg).corrections()
        self.assertEqual([(l["id"], l["label"], l["why"]) for l in labels], [(self.records()[-1]["id"], False, "said")])

    def test_the_not_for_you_button_labels_it_too(self):
        agent = self.make([[("text", "Owls are birds.")], [("text", "Fine.")]])
        self.decider(agent, noul(0.9))
        info = agent.say("tell me something about owls", spoken=True, heard=True)
        self.finish(agent, ident=info["id"])
        self.assertEqual(agent.not_for_me(info["chat"], info["id"]), {"ok": True})
        labels = decide.DecisionLog(self.cfg).corrections()
        self.assertEqual([(l["label"], l["why"]) for l in labels], [(False, "button")])
        typed = agent.say("what is two plus two", info["chat"])
        if typed.get("id") and not typed.get("instant"):
            self.finish(agent, ident=typed["id"])
        with self.assertRaises(ValueError):
            agent.not_for_me(info["chat"], typed["id"])             # not a reply to something overheard

    def test_i_was_talking_to_you_answers_what_was_left_alone(self):
        agent = self.make([[("text", "Owls are birds.")]])
        self.decider(agent, noul(0.1))
        dropped = agent.say("tell me something about owls", spoken=True, heard=True)
        self.assertTrue(dropped["ignored"])
        info = agent.say("JARVIS, I was talking to you", spoken=True)
        self.finish(agent, ident=info["id"])
        self.assertIn("tell me something about owls", self.procs[0].sent[0]["message"]["content"][0]["text"])
        labels = decide.DecisionLog(self.cfg).corrections()
        self.assertEqual([(l["label"], l["why"]) for l in labels], [(True, "said")])

    def test_asking_again_by_name_labels_the_silence_wrong(self):
        agent = self.make([[("text", "Owls are birds.")]])
        self.decider(agent, noul(0.1))
        agent.say("tell me something about owls", spoken=True, heard=True)
        info = agent.say("jarvis tell me something about owls", spoken=True)
        self.finish(agent, ident=info["id"])
        labels = decide.DecisionLog(self.cfg).corrections()
        self.assertEqual([(l["label"], l["why"]) for l in labels], [(True, "asked again")])


class TestWhichQuickAction(GateCase):
    def test_a_clear_command_is_done_at_once_with_no_question(self):
        agent = self.make()
        haiku = self.decider(agent, choice({"ai": 1.0}))
        started = time.time()
        info = agent.say("set a timer for five minutes", spoken=True)
        self.assertTrue(info.get("instant"))
        self.assertLess(time.time() - started, 1.0)
        self.assertEqual(haiku.asked, [])

    def test_a_short_command_with_other_words_is_checked_first(self):
        agent = self.make([[("text", "Which timer?")]])
        haiku = self.decider(agent, choice({"ai": 0.6, "quick_timer": 0.4}))
        info = agent.say("Set a timer for five minutes. And then the story went on and on for ages.", spoken=True, noisy=True, near=True)
        self.assertFalse(info.get("instant"), "not sure enough: the AI takes it")
        self.finish(agent, ident=info["id"])
        state, questions = haiku.asked[0]
        self.assertEqual(questions["q"]["type"], "choice")
        self.assertIn("ai", questions["q"]["criteria"])
        self.assertEqual(self.records()[-1]["kind"], "chooser")
        self.assertEqual(self.records()[-1]["action"], "ai")

    def test_and_done_when_it_is_sure(self):
        agent = self.make()
        options = {}

        def reply(questions):
            options.update(questions["q"]["criteria"])
            first = next(k for k in questions["q"]["criteria"] if k != "ai")
            return {"q": {k: (0.9 if k == first else 0.1 / (len(questions["q"]["criteria"]) - 1)) for k in questions["q"]["criteria"]}}
        self.decider(agent, reply)
        info = agent.say("Set a timer for five minutes. And then the story went on and on for ages.", spoken=True, noisy=True, near=True)
        self.assertTrue(info.get("instant"))
        self.assertTrue(any(k.startswith("quick_") for k in options))

    def test_safety_words_are_never_weighed(self):
        agent = self.make()
        haiku = self.decider(agent, choice({"ai": 1.0}))
        for word in ("stop", "go to sleep"):
            agent.say(word, spoken=True, noisy=True, near=True)
        self.assertEqual(haiku.asked, [])

    def test_with_no_answer_it_does_what_it_did_before(self):
        agent = self.make()
        self.decider(agent, fail=True)
        self.assertTrue(agent.say("Set a timer for five minutes. And then the story went on and on for ages.", spoken=True, noisy=True, near=True).get("instant"))


class TestDeciderSettingsApi(GuiTestCase):
    def test_settings_are_read_and_saved(self):
        status, now = self.req("POST", "/api/voice", {"action": "decider"})
        self.assertEqual((status, now["backend"]), (200, "auto"))
        self.assertNotIn("kev_url", now)
        status, now = self.req("POST", "/api/voice", {"action": "decider", "settings": {"backend": "off", "log": False}})
        self.assertEqual((status, now["backend"], now["log"]), (200, "off", False))
        self.assertEqual(self.req("POST", "/api/voice", {"action": "decider", "settings": {"answer": 2}})[0], 400)



class TestOneQuestionALine(GateCase):
    def test_overheard_i_was_talking_to_you_is_not_taken_as_a_correction(self):
        agent = self.make()
        haiku = self.decider(agent, noul(0.1))
        agent.say("delete the old photos folder", spoken=True, heard=True)
        again = agent.say("I was talking to you", spoken=True, heard=True)
        self.assertTrue(again["ignored"], "said to someone else: the dropped line is not run")
        self.assertEqual(self.procs, [])
        self.assertEqual(len(haiku.asked), 1, "the second line holds nothing to act on: no AI is asked")

    def test_a_command_said_near_the_microphone_over_a_film_is_done_at_once(self):
        assistant.configure(self.cfg, {"pc_control": True})
        agent = self.make()
        haiku = self.decider(agent, choice({"ai": 1.0}))
        done = agent.say("Pause the movie.", spoken=True, noisy=True, near=True)
        self.assertTrue(done.get("instant"))
        self.assertEqual(haiku.asked, [], "plainly said near the microphone: no question")

    def test_a_line_answered_by_the_gate_is_not_asked_about_again(self):
        assistant.configure(self.cfg, {"pc_control": True})
        agent = self.make()
        haiku = self.decider(agent, noul(0.9))
        done = agent.say("Pause the movie. I told you he would come back.", spoken=True, heard=True, noisy=True, near=True)
        self.assertTrue(done.get("instant"))
        self.assertEqual(len(haiku.asked), 1, "one question for the line, not one more for the command in it")

    def test_a_short_command_before_other_words_is_asked_about_once(self):
        assistant.configure(self.cfg, {"pc_control": True})
        agent = self.make([[("text", "Okay.")]])
        haiku = self.decider(agent, choice({"ai": 0.9}))
        info = agent.say("Pause the movie. I told you he would come back.", spoken=True, noisy=True, near=True)
        self.assertFalse(info.get("instant"))
        self.finish(agent, ident=info["id"])
        self.assertEqual(len(haiku.asked), 1)


if __name__ == "__main__":
    unittest.main()
