"""The AI its owner uses is started before anything is asked, and only that one."""
import time
from unittest import mock

from jcc import assistant, placement
from tests.test_assistant_voice import AssistantCase
from tests.test_codex_brain import Codexes

GPT = ("api", "chatgpt", "default")


class TestReadyAhead(AssistantCase):
    def agent(self, claude="ok", chatgpt=True, roomy=True):
        agent = self.make([("text", "Hi.")], [("text", "Hi.")])
        agent.codex_with = {"exe": "codex.exe", "popen": Codexes()}
        agent.brains = lambda: {"claude": claude, "chatgpt": chatgpt}
        agent._roomy = lambda: roomy
        return agent

    def settled(self, agent):
        until = time.time() + 5
        while time.time() < until:
            time.sleep(0.05)
            if not agent.warming:
                break
        return tuple(held and held.spec for held in (agent.spare, agent.spare_up))

    def begun(self, agent):
        agent.start()
        agent.poll(0)
        return self.settled(agent)

    def test_chatgpt_picked_in_the_window(self):
        placement.set_pref(self.cfg, "jcc-brain", "chatgpt:default")
        agent = self.agent()
        self.assertEqual(self.begun(agent), (GPT, None))
        self.assertEqual(self.procs, [], "no Claude is started for somebody who does not use it")
        spare = agent.spare
        info = agent.say("hello there", model="chatgpt:default")
        self.assertIs(agent.sessions[info["chat"]], spare, "the one that was ready answers")
        self.finish(agent, ident=info["id"])

    def test_another_ai_picked_while_jarvis_is_open(self):
        agent = self.agent()
        self.assertEqual(self.begun(agent), (("claude", "haiku"), ("claude", "sonnet")))
        first, second = agent.spare, agent.spare_up
        placement.set_pref(self.cfg, "jcc-brain", "chatgpt:default")
        agent._prewarm_soon(0)
        self.assertEqual(self.settled(agent), (GPT, None))
        self.assertFalse(first.alive() or second.alive(), "what is not used any more does not go on taking memory")

    def test_a_claude_model_picked_in_the_window(self):
        placement.set_pref(self.cfg, "jcc-brain", "opus")
        self.assertEqual(self.begun(self.agent()), (("claude", "opus"), None))

    def test_claude_cannot_answer(self):
        for claude in ("off", "free"):
            with self.subTest(claude):
                self.assertEqual(self.begun(self.agent(claude)), (GPT, None))

    def test_claude_has_used_its_allowance(self):
        agent = self.agent()
        agent.cool["claude"] = time.time() + 900
        self.assertEqual(self.begun(agent), (GPT, None))

    def test_nothing_where_neither_can_answer(self):
        self.assertEqual(self.begun(self.agent("off", False)), (None, None))
        agent = self.agent("off")
        agent.cool["api:chatgpt"] = time.time() + 900
        self.assertEqual(self.begun(agent), (None, None))

    def test_a_service_with_a_key_is_not_started(self):
        placement.set_pref(self.cfg, "jcc-brain", "groq:some-model")
        self.assertEqual(self.begun(self.agent()), (None, None))
        self.assertEqual(self.procs, [])

    def test_a_pick_that_is_nothing_is_left_out(self):
        placement.set_pref(self.cfg, "jcc-brain", "nonsense")
        self.assertEqual(self.begun(self.agent())[0], ("claude", "haiku"))

    def test_little_memory(self):
        placement.set_pref(self.cfg, "jcc-brain", "chatgpt:default")
        agent = self.agent()
        with mock.patch.object(assistant, "light_mode", lambda cfg: True):
            self.assertEqual(self.begun(agent), (None, None))

    def test_one_whose_codex_has_ended_meanwhile_is_not_used(self):
        placement.set_pref(self.cfg, "jcc-brain", "chatgpt:default")
        agent = self.agent()
        self.begun(agent)
        spare = agent.spare
        spare.open = mock.Mock(state="ready")
        spare.open.proc.poll.return_value = 1
        info = agent.say("hello there", model="chatgpt:default")
        self.assertIsNot(agent.sessions[info["chat"]], spare)
        self.assertFalse(spare.alive())
        self.finish(agent, ident=info["id"])

    def test_an_allowance_that_runs_out_ends_only_its_own(self):
        out = {"error": "", "limit": "limit", "until": time.time() + 900}
        for ended, kept in ((GPT, ("claude", "haiku")), (("claude", "haiku"), GPT)):
            with self.subTest(ended):
                agent = self.agent()
                options, helper = assistant.settings(self.cfg), assistant.active_assistant(self.cfg)
                agent.spare, agent.spare_up = agent._spawn(ended, options, helper), agent._spawn(kept, options, helper)
                gone, stays = agent.spare, agent.spare_up
                agent._cooled(mock.Mock(stopping=False), agent._spawn(ended, options, helper), dict(out))
                self.assertFalse(gone.alive())
                self.assertTrue(stays.alive(), "a limit of one AI leaves the other waiting")
                self.assertEqual((agent.spare, agent.spare_up), (None, stays))

    def test_no_more_chats_stay_open_than_the_limit_also_with_one_ready(self):
        placement.set_pref(self.cfg, "jcc-brain", "chatgpt:default")
        agent = self.agent()
        self.begun(agent)
        for _ in range(assistant.limits(self.cfg)[0] + 2):
            info = agent.say("hello there", model="chatgpt:default")
            self.finish(agent, ident=info["id"])
            agent._prewarm_soon(0)
            self.settled(agent)
        self.assertLessEqual(len(agent.sessions) + len(agent.alt), assistant.limits(self.cfg)[0])

    def test_a_request_does_not_wait_for_an_older_program_to_end(self):
        agent = self.agent()
        chats = [f"20261225-10101{n}-abcd" for n in range(assistant.limits(self.cfg)[0] + 1)]
        options, helper = assistant.settings(self.cfg), assistant.active_assistant(self.cfg)
        for chat in chats[:-1]:
            agent._session(chat, GPT, options, helper)[0].close = lambda: time.sleep(1.5)
        began = time.monotonic()
        agent._session(chats[-1], GPT, options, helper)
        self.assertLess(time.monotonic() - began, 1.0)

    def test_jarvis_quits_only_when_older_programs_have_ended(self):
        agent, ended = self.agent(), []
        session = agent._session("20261225-101010-abcd", GPT, assistant.settings(self.cfg), assistant.active_assistant(self.cfg))[0]
        session.close = lambda: (time.sleep(0.5), ended.append(1))
        with agent.lock:
            agent._end(session, wait=False)
        agent.close()
        self.assertEqual(ended, [1])

    def slowly(self, agent, seconds=0.6):
        """An AI whose program takes its time to start. Gives everything that was started."""
        made, spawn = [], agent._spawn

        def slow(*asked):
            session = spawn(*asked)
            made.append(session)
            time.sleep(seconds)
            return session
        agent._spawn = slow
        return made

    def test_another_ai_picked_while_the_first_is_being_started(self):
        agent = self.agent()
        made = self.slowly(agent)
        placement.set_pref(self.cfg, "jcc-brain", "opus")
        agent.start()
        agent.poll(0)
        until = time.time() + 5
        while not made and time.time() < until:
            time.sleep(0.02)
        for pick in ("sonnet", "chatgpt:default"):
            placement.set_pref(self.cfg, "jcc-brain", pick)
            agent._prewarm_soon(0.3)
        self.assertEqual(self.settled(agent), (GPT, None))
        self.assertEqual([one.spec for one in made if one.alive()], [GPT], "one is kept waiting, and it is the one picked last")

    def test_quitting_while_one_is_being_started(self):
        agent = self.agent()
        made = self.slowly(agent)
        placement.set_pref(self.cfg, "jcc-brain", "chatgpt:default")
        agent.start()
        agent.poll(0)
        until = time.time() + 5
        while not made and time.time() < until:
            time.sleep(0.02)
        agent.close()
        self.assertTrue(made)
        self.assertEqual([one for one in made if one.alive()], [], "nothing is left running")
        self.assertEqual((agent.spare, agent.spare_up), (None, None))

    def test_quitting_does_not_wait_for_a_start_that_has_not_begun(self):
        agent = self.agent()
        self.begun(agent)
        agent._prewarm_soon(30)
        began = time.monotonic()
        agent.close()
        self.assertLess(time.monotonic() - began, 2)
