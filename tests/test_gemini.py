"""Gemini as the AI JARVIS talks with: whole requests, several tools long, against a stand-in as strict as Google's own service."""
import threading
import time
from unittest import mock

from jcc import assistant, failover, model_notes, providers, standin, voice_tools
from tests.fake_google import KEY, FakeGoogle, undescribed
from tests.helpers import as_windows
from tests.test_assistant_voice import AssistantCase

LITE, HELIUM = "gemini:gemini-3.5-flash-lite", "gemini:gemini-helium"


class Box:
    """The real tools program's own way of handling a call (voice_tools.handle), with the PC behind it replaced: each tool asks at
    JARVIS's real gate, and what it would have done is only written down."""

    def __init__(self, agent, done):
        self.agent, self.done, self.closed = agent, done, False
        box = voice_tools.Toolbox(None, self.service, lambda command, folder, timeout: (self.done.append(("command", command)), (0, "Done."))[1],
                                  mock.Mock(), windows=mock.Mock(all=lambda: []))
        box.hands = None
        box.set_timer = lambda **how: self.gated(box, "set_timer", how)
        box.media = lambda **how: self.gated(box, "media", how)
        box.recall_memory = lambda **how: self.gated(box, "recall_memory", how)
        box.send_email = lambda **how: self.gated(box, "send_email", how)
        self.box = box

    def gated(self, box, name, how):
        box.gate(name, how)
        self.done.append((name, how))
        return f"{name} is done."

    def service(self, op, payload, **_):
        session = next(iter(self.agent.sessions.values()))
        return self.agent.gate(session.id, payload["tool"], payload["args"]) if op == "gate" else {}

    def tools(self):
        return voice_tools.handle(self.box, {"id": 1, "method": "tools/list"})["result"]["tools"]

    def call(self, name, arguments):
        result = voice_tools.handle(self.box, {"id": 2, "method": "tools/call", "params": {"name": name, "arguments": arguments}})["result"]
        return "\n".join(part.get("text", "") for part in result["content"]), bool(result.get("isError"))

    def alive(self):
        return not self.closed

    def close(self):
        self.closed = True


@as_windows
class GeminiCase(AssistantCase):
    def setUp(self):
        super().setUp()
        self.google = FakeGoogle()
        self.addCleanup(self.google.close)
        for change in (mock.patch.dict(providers.CATALOG["gemini"], {"base": self.google.address}),
                       mock.patch.object(providers, "_key", lambda ident: KEY if ident == "gemini" else None)):
            change.start()
            self.addCleanup(change.stop)
        for known in (providers._models, providers._failed, providers._plainly):
            known.clear()
            self.addCleanup(known.clear)
        self.done, self.boxes = [], []

    def talk(self, *replies):
        self.google.replies = list(replies)
        agent = self.make()
        agent.tool_helper = lambda: self.boxes.append(Box(agent, self.done)) or self.boxes[-1]
        return agent

    def ask(self, agent, text, chat=None, **how):
        since = agent.poll(0)["next"]
        info = agent.say(text, chat, model=how.pop("model", LITE), **{"spoken": True, **how})
        return info, since

    def said(self, agent, since):
        events = self.finish(agent, since)
        self.assertEqual([e["text"] for e in events if e["k"] == "notice"], [], "Gemini itself answered: nothing else had to step in")
        self.assertEqual(self.procs, [], "Claude was never started")
        return events[-1]


class TestGeminiAnswers(GeminiCase):
    def test_a_task_of_several_steps_is_carried_through_by_gemini_itself(self):
        agent = self.talk([("set_timer", {"duration": "5 minutes"})], [("media", {"action": "pause"})], ["The timer is set ", "and the music is paused."])
        info, since = self.ask(agent, "put on a five minute timer then pause that song for me")
        end = self.said(agent, since)
        self.assertEqual((end["status"], end["text"]), ("done", "The timer is set and the music is paused."))
        self.assertEqual(self.done, [("set_timer", {"duration": "5 minutes"}), ("media", {"action": "pause"})])
        self.assertEqual(self.google.refused, [])
        message = assistant.Chats(self.cfg).get(info["chat"])["messages"][-1]
        self.assertEqual((message["agent"], message["model"]), ("gemini", "gemini-3.5-flash-lite"))

    def test_two_things_asked_for_at_once_are_both_done(self):
        agent = self.talk([("set_timer", {"duration": "5 minutes"}), ("media", {"action": "pause"})], ["Both done."])
        _, since = self.ask(agent, "put on a five minute timer and also pause that song for me")
        self.assertEqual(self.said(agent, since)["text"], "Both done.")
        self.assertEqual([name for name, _ in self.done], ["set_timer", "media"])
        self.assertEqual(self.google.refused, [])

    def test_a_spoken_request_gets_the_shortest_thinking_its_model_takes(self):
        for model, spoken, effort in ((LITE, True, "minimal"), (HELIUM, True, "minimal"), ("gemini:gemini-4-neon", True, "low"), ("gemini:gemini-3.8-flash", True, "low"),
                                      ("gemini:gemini-flash-latest", True, "low"), (LITE, False, "low")):
            agent = self.talk(["Hello."])
            _, since = self.ask(agent, "tell me something about rivers", model=model, spoken=spoken)
            self.assertEqual(self.said(agent, since)["text"], "Hello.")
            sent = self.google.seen[-1]
            self.assertEqual((sent["model"], sent["reasoning_effort"]), (model.split(":")[1], effort))
            self.assertNotIn("temperature", sent)
            self.assertGreater(sent["max_tokens"], 4000, "its thinking counts towards the limit")
        self.assertEqual(self.google.refused, [])

    def test_a_model_that_turns_the_setting_down_is_asked_without_it_from_then_on(self):
        with mock.patch.object(providers, "BRIEFLY", providers.re.compile("neon")):
            for asked in (2, 1):
                self.google.seen.clear()
                self.google.replies = [["Hello."]]
                pieces = list(providers.stream(self.cfg, "gemini", "gemini-4-neon", [{"role": "user", "content": "hi"}], effort="quick"))
                self.assertEqual("".join(p.get("text", "") for p in pieces), "Hello.")
                self.assertEqual(len(self.google.seen), asked)
        self.assertEqual(len(self.google.refused), 1)

    def test_an_answer_that_ran_out_while_thinking_is_trouble_and_not_silence(self):
        with mock.patch.object(providers, "THINKING", {"minimal": 0, "low": 0, "": 0}), self.assertRaisesRegex(providers.ProviderError, "stopped answering"):
            list(providers.stream(self.cfg, "gemini", "gemini-helium", [{"role": "user", "content": "hi"}], max_tokens=900))

    def test_a_question_to_it_leaves_room_for_its_thinking(self):
        self.google.replies = [["Four."]]
        self.assertEqual(providers.ask(self.cfg, "gemini", "gemini-helium", "Be brief.", "2+2?", max_tokens=300)["text"], "Four.")

    def test_after_stop_the_same_chat_can_go_on(self):
        agent = self.talk([("set_timer", {"duration": "5 minutes"}), ("media", {"action": "pause"})])
        started, let = threading.Event(), threading.Event()
        real = Box.gated

        def slow(box, inner, name, how):
            started.set()
            let.wait(5)
            return real(box, inner, name, how)
        with mock.patch.object(Box, "gated", slow):
            info, since = self.ask(agent, "put on a five minute timer and also pause that song for me")
            self.assertTrue(started.wait(5))
            agent.stop(info["chat"])
            let.set()
            self.finish(agent, since)
        self.google.replies = [["Of course."]]
        _, since = self.ask(agent, "tell me something about rivers instead", info["chat"])
        self.assertEqual(self.said(agent, since)["text"], "Of course.")
        self.assertEqual(self.google.refused, [])
        self.assertNotIn(("media", {"action": "pause"}), self.done)

    def test_a_conversation_cut_off_between_two_tools_can_go_on(self):
        self.google.replies = [[("set_timer", {"duration": "5 minutes"}), ("media", {"action": "pause"})], ["Of course."]]
        session = standin.ApiSession(self.cfg, "gemini", "gemini-3.5-flash-lite", "You are JARVIS.", "s1", helper=lambda: mock.Mock(
            tools=lambda: [], call=lambda name, arguments: session.stopped.set() or ("Done.", False)))
        self.assertEqual([e for e in session.events("[spoken] both please") if e["type"] == "result"], [])
        self.assertEqual([e["result"] for e in session.events("[spoken] never mind") if e["type"] == "result"], ["Of course."])
        self.assertEqual(self.google.refused, [])


class TestGeminiAsksFirst(GeminiCase):
    """What JARVIS may do without asking does not depend on which AI is asking."""

    def refused_then_allowed(self, call, words, happened, **how):
        for yes in (False, True):
            self.done.clear()
            agent = self.talk([call], ["Very well."])
            _, since = self.ask(agent, words, **how)
            question = self.answer(agent, yes)
            self.assertEqual(self.said(agent, since)["status"], "done")
            self.assertEqual([entry[0] for entry in self.done], [happened] if yes else [], question["question"])
            report = self.google.seen[-1]["messages"][-1]["content"]
            self.assertIn("said no" if not yes else "one", report)
        return question

    def test_sending_an_email_waits_for_a_yes(self):
        asked = self.refused_then_allowed(("send_email", {"to": "a@b.co", "subject": "Hi", "body": "Hello"}), "send a quick hello to a@b.co for me", "send_email")
        self.assertIn("a@b.co", asked["question"])

    def test_deleting_waits_for_a_yes_even_through_the_less_common_tools(self):
        details = '{"command": "Remove-Item C:\\\\temp\\\\x.txt"}'         # (as Gemini gives them: JSON in words)
        asked = self.refused_then_allowed(("more", {"tool": "run_command", "arguments": details}), "get rid of that old temp file for me", "command")
        self.assertEqual(asked["question"], "Shall I run this command?")

    def test_what_was_only_overheard_is_marked_and_still_waits_for_a_yes(self):
        self.refused_then_allowed(("send_email", {"to": "a@b.co", "subject": "Hi", "body": "Hello"}), "send a quick hello to a@b.co for me", "send_email", heard=True)
        self.assertTrue(self.google.seen[-1]["messages"][1]["content"].startswith("[heard]"))

    def test_with_pc_control_off_it_cannot_reach_the_pc(self):
        assistant.configure(self.cfg, {"pc_control": False})
        agent = self.talk([("run_command", {"command": "Get-ChildItem"})], ["I can't do that."])
        _, since = self.ask(agent, "list the files on my desktop for me please")
        self.said(agent, since)
        self.assertEqual(self.done, [])


class TestTheTools(GeminiCase):
    def test_gemini_is_given_every_tool_in_a_shape_google_takes(self):
        offered = voice_tools.offered()
        tools = standin.for_google(standin.shape(offered, False))
        self.assertEqual({t["function"]["name"] for t in tools}, {t["name"] for t in offered} - set(standin.NO_PICTURES))
        self.assertFalse([t["function"]["name"] for t in tools if undescribed(t["function"].get("parameters", {"type": "string"}))])
        self.assertIn("more", {t["function"]["name"] for t in tools}, "the less common ones are in reach too")

    def test_details_in_words_are_read_back(self):
        self.assertEqual(standin.plain_arguments("more", {"tool": "recall_memory", "arguments": '{"query": "tea"}'}), {"tool": "recall_memory", "arguments": {"query": "tea"}})
        steps = {"steps": [{"tool": "press_keys", "arguments": '{"keys": "enter"}'}, {"tool": "scroll", "arguments": {"amount": 1}}, {"tool": "x", "arguments": "nonsense"}]}
        self.assertEqual([s["arguments"] for s in standin.plain_arguments("do_steps", steps)["steps"]], [{"keys": "enter"}, {"amount": 1}, "nonsense"])
        self.assertEqual(steps["steps"][0]["arguments"], '{"keys": "enter"}', "what it wrote is kept as it wrote it")
        self.assertEqual(standin.plain_arguments("remember", {"arguments": "{}"}), {"arguments": "{}"})

    def test_a_new_chat_does_not_wait_for_the_tools_to_start(self):
        agent = self.talk(["Hello."], ["Hello again."])
        _, since = self.ask(agent, "tell me something about rivers")
        self.said(agent, since)
        ready = threading.Event()
        quick = agent.tool_helper
        agent.tool_helper = lambda: ready.wait(8) and quick()
        _, since = self.ask(agent, "tell me something about lakes")
        self.assertEqual(self.said(agent, since)["text"], "Hello again.")
        self.assertFalse(ready.is_set())
        for chat in list(agent.sessions):
            agent._drop(chat)
        ready.set()
        deadline = time.time() + 4
        while time.time() < deadline and not (len(self.boxes) == 2 and self.boxes[1].closed):
            time.sleep(0.02)
        self.assertTrue(self.boxes[1].closed, "one that was still starting when its chat was closed is not left running")

    def test_a_long_task_keeps_the_request_and_whole_steps(self):
        session = standin.ApiSession(None, "gemini", "gemini-helium", "You are JARVIS.", "s1")
        session.messages += [{"role": "user", "content": "old"}, {"role": "assistant", "content": "old answer"}, {"role": "user", "content": "the request"}]
        for step in range(20):
            session.messages += [{"role": "assistant", "tool_calls": [{"id": f"a{step}"}, {"id": f"b{step}"}]},
                                 {"role": "tool", "tool_call_id": f"a{step}", "content": "x"}, {"role": "tool", "tool_call_id": f"b{step}", "content": "x"}]
        sent = session._window()
        self.assertEqual([m["role"] for m in sent[:3]], ["system", "user", "assistant"])
        self.assertEqual(sent[1]["content"], "the request")
        self.assertEqual((len(sent) - 2) % 3, 0)
        self.assertEqual(sent[-1]["tool_call_id"], "b19")
        self.assertLessEqual(len(sent), 32)


class TestTheModels(GeminiCase):
    def test_the_fastest_is_the_usual_one_and_two_are_shown_by_name(self):
        offered = providers.models(self.cfg, "gemini")
        self.assertFalse([m for m in offered if "live" in m or "omni" in m or "decision" in m or "genie" in m or "embedding" in m], "only models one can chat with")
        entry = providers.describe(self.cfg, "gemini")
        self.assertEqual(entry["model"], "gemini-3.5-flash-lite")
        self.assertEqual([p["model"] for p in entry["picks"]], ["gemini-3.5-flash-lite", "gemini-helium"])
        self.assertEqual(providers.choices(self.cfg, "gemini"), ["gemini-3.5-flash-lite", "gemini-helium"])
        self.assertIn("improve its products", entry["about"], "said before a free key is given")
        providers.choose_model(self.cfg, "gemini", "gemini-4-neon")
        self.assertEqual(providers.describe(self.cfg, "gemini")["model"], "gemini-4-neon", "the owner's own choice stays")

    def test_a_key_without_them_still_has_a_usual_model(self):
        providers._models["gemini"] = (time.time(), ["gemini-2.5-flash", "gemini-2.5-pro"])
        self.assertEqual((providers.default_model(self.cfg, "gemini"), providers.picks("gemini")), ("gemini-2.5-flash", []))

    def test_the_new_names_are_known(self):
        for model, tier in (("gemini-3.5-flash-lite", failover.FAST), ("gemini-helium", failover.MID), ("gemini-4-neon", failover.TOP), ("gemini-4-carbon", failover.TOP)):
            self.assertEqual(failover.tier("gemini", model), tier, model)
        self.assertIn("paid", model_notes.about("gemini-4-neon", "gemini"))
        self.assertIn("free key", model_notes.about("gemini-helium", "gemini"))
