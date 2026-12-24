"""ChatGPT as JARVIS's brain, through Codex and the owner's ChatGPT sign-in (jcc/codex_brain.py), and the accounts that
decide who answers (jcc/accounts.py): a Claude free plan is told apart and left out. A fake Codex process throughout:
nothing here starts the real Codex or Claude, or reads the real sign-ins."""
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from jcc import accounts, agents, assistant, codex_brain
from tests.test_brain import LIMIT, BrainCase
from tests.test_assistant_voice import AssistantCase


class Inbox(io.StringIO):
    """A process's stdin that keeps what was written to it once it is closed."""
    kept = ""

    def close(self):
        self.kept = self.getvalue()
        super().close()


class FakeCodex:
    """`codex exec --json`: the request arrives on stdin, the events go out on stdout as JSON lines."""

    def __init__(self, events, stderr="", code=0):
        self.stdin, self.stdout, self.stderr = Inbox(), io.StringIO("".join(json.dumps(e) + "\n" for e in events)), io.StringIO(stderr)
        self.code, self.pid, self.argv, self.kw = code, 0, [], {}

    def poll(self):
        return self.code

    def wait(self, timeout=None):
        return self.code

    def kill(self):
        pass


def answer(text, tool=None, usage=(5000, 4000, 30)):
    events = [{"type": "thread.started", "thread_id": "t1"}, {"type": "turn.started"}]
    if tool:
        events.append({"type": "item.started", "item": {"id": "i0", "type": "mcp_tool_call", "server": "jarvis", "tool": tool[0], "arguments": tool[1], "status": "in_progress"}})
        events.append({"type": "item.completed", "item": {"id": "i0", "type": "mcp_tool_call", "server": "jarvis", "tool": tool[0], "status": "completed"}})
    events.append({"type": "item.completed", "item": {"id": "i1", "type": "error", "message": "Codex is ignoring a setting it does not know"}})
    events.append({"type": "item.completed", "item": {"id": "i2", "type": "agent_message", "text": text}})
    events.append({"type": "turn.completed", "usage": {"input_tokens": usage[0], "cached_input_tokens": usage[1], "output_tokens": usage[2]}})
    return events


class Codexes:
    """Hands out a FakeCodex for each request, from a list of scripts, and keeps them."""

    def __init__(self, *scripts):
        self.scripts, self.made = list(scripts), []

    def __call__(self, argv, **kw):
        proc = FakeCodex(*self.scripts.pop(0)) if self.scripts else FakeCodex(answer("Okay."))
        proc.argv, proc.kw = argv, kw
        self.made.append(proc)
        return proc


class TestTheCommand(unittest.TestCase):
    def test_codex_runs_as_a_talker_with_jarvis_tools_and_nothing_of_its_own(self):
        argv = codex_brain.command("codex.exe", Path("C:/state/assistant/codex-1.md"), Path("C:/state/assistant"), python="python.exe")
        line = " ".join(argv)
        for part in ("exec --json --ephemeral --ignore-user-config --skip-git-repo-check -s read-only", "features.shell_tool=false",
                     "features.computer_use=false", "features.plugins=false", 'approval_policy="never"', 'web_search="live"',
                     'mcp_servers.jarvis.default_tools_approval_mode="approve"', "include_environment_context=false"):
            self.assertIn(part, line)
        self.assertIn('mcp_servers.jarvis.args=["-m", "jcc.voice_tools"]', argv)
        self.assertEqual(argv[-1], "-", "the request goes in on stdin, never on the command line")
        self.assertNotIn("-m", argv, "the plan's own model unless one is picked")
        self.assertEqual(codex_brain.command("codex.exe", Path("i.md"), Path("."), "gpt-5.5", "python.exe")[-3:], ["-m", "gpt-5.5", "-"])
        self.assertIn("JCC_VOICE_KEY", line, "the tools helper's key is passed by name, through the environment")


class TestTheSession(AssistantCase):
    def session(self, codexes, **kw):
        return codex_brain.CodexSession(self.cfg, "default", "You are JARVIS.", "abc123", 1234, "secret-helper-key", True, exe="codex.exe", popen=codexes, **kw)

    def test_tools_and_words_are_reported_like_claudes_and_the_talk_is_handed_back(self):
        codexes = Codexes((answer("Opened it.", ("open_app", {"name": "Notepad"})),), (answer("You asked me to open Notepad."),))
        session = self.session(codexes)
        events = list(session.events("[typed] open notepad"))
        starts = [e["event"] for e in events if e.get("type") == "stream_event" and e["event"]["type"] == "content_block_start"]
        self.assertEqual(starts[0]["content_block"], {"type": "tool_use", "name": "mcp__jarvis__open_app"})
        deltas = [e["event"]["delta"] for e in events if e.get("type") == "stream_event" and e["event"]["type"] == "content_block_delta"]
        self.assertEqual(json.loads(deltas[0]["partial_json"]), {"name": "Notepad"})
        self.assertEqual(deltas[-1], {"type": "text_delta", "text": "Opened it."})
        self.assertEqual(events[-1], {"type": "result", "is_error": False, "result": "Opened it.", "usage": {"input": 5000, "cached": 4000, "output": 30}})
        first = codexes.made[0]
        self.assertEqual(first.stdin.kept, "[typed] open notepad")
        self.assertNotIn("secret-helper-key", " ".join(first.argv), "the key is never on a command line")
        self.assertEqual(first.kw["env"]["JCC_VOICE_KEY"], "secret-helper-key")
        self.assertEqual(Path(session.instructions).read_text("utf-8"), "You are JARVIS.")
        # Codex starts afresh each time: the talk so far is handed back with the next request.
        list(session.events("[typed] what did I ask?"))
        self.assertIn('User: [typed] open notepad\n(Tools you used: open_app({"name": "Notepad"}))\nYou: Opened it.', codexes.made[1].stdin.kept)
        self.assertNotIn("model_reasoning_effort", " ".join(codexes.made[0].argv), "typed: the model thinks as hard as it likes")
        self.assertTrue(codexes.made[1].stdin.kept.endswith("Now:\n[typed] what did I ask?"))
        session.close()
        self.assertFalse(Path(session.instructions).exists(), "its instructions file goes with it")

    def test_something_said_out_loud_is_answered_without_long_thinking(self):
        codexes = Codexes()
        session = self.session(codexes)
        list(session.events("Earlier in this chat:\nstuff\n\n[spoken] what's the weather"))
        self.assertIn('model_reasoning_effort="low"', codexes.made[0].argv)
        session.close()

    def test_a_missing_sign_in_is_said_plainly_and_brings_in_another_brain(self):
        failed = [{"type": "turn.failed", "error": {"message": "Not logged in. Please run codex login."}}]
        session = self.session(Codexes((failed,)))
        result = list(session.events("hello"))[-1]
        self.assertTrue(result["is_error"])
        self.assertIn("ChatGPT is not signed in", result["result"])
        self.assertTrue(assistant.TROUBLE.search(result["result"]), "another brain is asked instead")

    def test_a_used_up_chatgpt_plan_is_a_limit(self):
        failed = [{"type": "error", "message": "You've hit your usage limit. Upgrade to Plus to continue using Codex, or try again at 5:23 PM."}]
        result = list(self.session(Codexes((failed,))).events("hello"))[-1]
        self.assertTrue(result["is_error"] and assistant.is_limit(result["result"]))

    def _slow(self, events, pauses):
        """A Codex that prints its events slowly (pauses[i] seconds before event i) and stops when it is stopped."""
        proc = FakeCodex([])
        proc.code, proc.killed = None, False

        def lines():
            for event, pause in zip(events, pauses):
                end = time.monotonic() + pause
                while time.monotonic() < end:
                    if proc.killed:
                        return
                    time.sleep(0.01)
                yield json.dumps(event) + "\n"
            proc.code = 0
        proc.stdout = lines()
        return proc

    def _run(self, proc, quiet):
        session = self.session(lambda argv, **kw: proc)
        def kill(_self=None):
            proc.killed, proc.code = True, 1
        with mock.patch.object(codex_brain, "QUIET", quiet), mock.patch.object(codex_brain, "TOOL_QUIET", quiet), \
             mock.patch.object(codex_brain.CodexSession, "_kill", kill), \
             mock.patch.object(codex_brain, "LOOK", 0.02):
            return list(session.events("open notepad, then calculator, then paint"))[-1]

    def test_a_request_of_many_steps_is_not_cut_off_between_them(self):
        # Each step comes well inside the quiet limit, but the whole request takes several times longer than it.
        steps = answer("Opened all three.", ("open_app", {"name": "Notepad"}))
        result = self._run(self._slow(steps, [0.15] * len(steps)), quiet=0.4)
        self.assertFalse(result["is_error"], result)
        self.assertEqual(result["result"], "Opened all three.")

    def test_a_codex_that_goes_quiet_is_stopped_and_says_so(self):
        steps = answer("never said")
        result = self._run(self._slow(steps, [0.0, 0.0, 5.0] + [0.0] * (len(steps) - 3)), quiet=0.3)
        self.assertTrue(result["is_error"])
        self.assertIn("stopped responding", result["result"])

    def test_without_codex_it_cannot_start(self):
        with mock.patch.object(agents, "resolve_command", lambda name: None):
            with self.assertRaisesRegex(ValueError, "Codex is not installed"):
                codex_brain.CodexSession(self.cfg, "default", "x", "id", 1, "k", True)


class TestWhoAnswers(BrainCase):
    def with_accounts(self, agent, claude, chatgpt, *scripts):
        agent.brains = lambda: {"claude": claude, "chatgpt": chatgpt}
        self.codexes = Codexes(*scripts)
        agent.codex_with = {"exe": "codex.exe", "popen": self.codexes}
        return agent

    def test_chatgpt_answers_when_claude_is_on_its_free_plan(self):
        agent = self.with_accounts(self.agent(), "free", True, (answer("Hello from ChatGPT."),))
        info = agent.say("hello there")
        events = self.finish(agent)
        self.assertEqual((events[-1]["status"], events[-1]["text"]), ("done", "Hello from ChatGPT."))
        self.assertEqual(self.procs, [], "Claude is not even started")
        self.assertFalse([e for e in events if e["k"] == "notice"], "ChatGPT is the brain here, not a stand-in to announce")
        message = assistant.Chats(self.cfg).get(info["chat"])["messages"][-1]
        self.assertEqual((message["agent"], message["model"]), ("chatgpt", "default"))
        self.assertIn("[typed] hello there", self.codexes.made[0].stdin.kept)

    def test_a_claude_free_plan_alone_is_explained(self):
        assistant.configure(self.cfg, {"standin": False, "resume": False})
        agent = self.with_accounts(self.agent(), "free", False)
        agent.say("hello there")
        events = self.finish(agent)
        self.assertEqual(events[-1]["status"], "failed")
        self.assertIn("free plan does not include Claude Code", events[-1]["text"])
        self.assertEqual((self.procs, self.codexes.made), ([], []))

    def test_with_no_ai_connected_a_question_says_so_and_offers_to_connect_one(self):
        from jcc import providers
        no_keys = mock.patch.object(providers, "_key", lambda ident: None)
        no_keys.start()
        self.addCleanup(no_keys.stop)
        agent = self.with_accounts(self.agent(), "off", False)
        agent.cool["claude"] = time.time() + 600            # (it was tried a moment ago, signed out)
        info = agent.say("hello there")
        events = self.finish(agent)
        self.assertEqual((events[-1]["status"], events[-1]["text"]), ("failed", assistant.NO_AI))
        self.assertNotIn("limit", events[-1]["text"])
        message = assistant.Chats(self.cfg).get(info["chat"])["messages"][-1]
        self.assertEqual((message["needs"], message["model"]), ("ai", "none"), "and no AI is named as its writer")
        self.assertEqual(agent.waiting, [], "nothing waits for an AI that is not there")

    def test_a_claude_that_cannot_be_started_leaves_it_to_chatgpt(self):
        def broken(*a, **k):
            raise OSError("blocked")
        from jcc import providers
        no_keys = mock.patch.object(providers, "_key", lambda ident: None)
        no_keys.start()
        self.addCleanup(no_keys.stop)
        for chatgpt, status, text in ((True, "done", "From ChatGPT."), (False, "failed", "could not be started")):
            agent = self.with_accounts(self.agent(), "ok", chatgpt, (answer("From ChatGPT."),))
            agent.popen = broken
            agent.say("hello there")
            last = self.finish(agent)[-1]
            self.assertEqual(last["status"], status, last)
            self.assertIn(text, last["text"])

    def test_an_account_just_signed_in_answers_at_once(self):
        agent = self.with_accounts(self.agent([[("text", "Hello.")]]), "ok", False)
        later = time.time() + 600
        agent.cool = {"claude": later, "claude:opus": later, "api:chatgpt": later, "api:chatgpt:gpt-9": later, "api:groq": later}
        agent.limited = {"claude:opus": later}
        agent.signed_in("claude")
        self.assertEqual(set(agent.cool), {"claude:opus", "api:chatgpt", "api:chatgpt:gpt-9", "api:groq"}, "a used-up allowance goes on resting")
        agent.signed_in("codex")
        self.assertEqual(set(agent.cool), {"claude:opus", "api:groq"})
        agent.say("hello there")
        self.assertEqual(self.finish(agent)[-1]["text"], "Hello.")

    def test_when_claude_runs_out_chatgpt_carries_on_before_any_paid_key(self):
        agent = self.with_accounts(self.agent([[("limit", LIMIT)]]), "ok", True, (answer("Carrying on."),))
        agent.say("hello there", spoken=True)
        events = self.finish(agent)
        self.assertEqual(events[-1]["text"], "Carrying on.")
        notice = next(e for e in events if e["k"] == "notice")
        self.assertEqual((notice["text"], notice["say"]), ("Claude has reached its limit. ChatGPT is finishing this.", False), "a quiet line, not spoken, even to a spoken request")
        self.assertEqual(self.asked, [], "the Groq key was not needed")

    def test_a_picked_model_that_is_resting_already_is_named_quietly(self):
        agent = self.with_accounts(self.agent([[("text", "From Sonnet.")]]), "ok", False)
        agent.cool["claude:opus"] = time.time() + 3600
        agent.say("hello there", spoken=True, model="opus")
        events = self.finish(agent)
        self.assertEqual(events[-1]["text"], "From Sonnet.")
        self.assertEqual([(e["text"], e["say"]) for e in events if e["k"] == "notice"], [("Claude Sonnet answered this.", False)])

    def test_chatgpt_can_be_picked(self):
        self.assertTrue(assistant.valid_choice("chatgpt:default"))
        assistant.configure(self.cfg, {"model": "chatgpt:default"})
        agent = self.with_accounts(self.agent([[("text", "From Claude.")]]), "ok", True, (answer("From ChatGPT."),))
        agent.say("hello there")
        self.assertEqual(self.finish(agent)[-1]["text"], "From ChatGPT.")
        self.assertEqual(self.procs, [])

    def test_a_model_the_plan_refuses_rests_and_the_next_one_answers(self):
        refused = "The 'gpt-9' model is not supported when using Codex with a ChatGPT account."
        failed = [{"type": "thread.started", "thread_id": "t1"}, {"type": "turn.started"},
                  {"type": "error", "message": refused}, {"type": "turn.failed", "error": {"message": refused}}]
        agent = self.with_accounts(self.agent([[("text", "From Claude.")]]), "ok", True, (failed,), (answer("From ChatGPT."),))
        with mock.patch.object(codex_brain, "_listed", (time.time(), [])):
            agent.say("hello there", model="chatgpt:gpt-9")
            events = self.finish(agent)
        self.assertEqual((events[-1]["status"], events[-1]["text"]), ("done", "From ChatGPT."))
        self.assertEqual(self.codexes.made[0].argv[-3:-1], ["-m", "gpt-9"])
        self.assertNotIn("-m", self.codexes.made[1].argv, "then the plan's own model")
        self.assertIn("api:chatgpt:gpt-9", agent.cool)
        self.assertNotIn("api:chatgpt", agent.cool, "only the refused model rests")


class ThePickedModelAndWhatFollowsIt(BrainCase):
    """The model bar's pick answers first; then its maker's other models, nearest first; then the accounts signed in with;
    then the services connected with a key."""
    LISTED = ("gpt-6.2-sol", "gpt-6.2-astra", "gpt-6.1-terra", "gpt-6.1-sol")

    def plan(self, choice, standin=True, chatgpt=True):
        from jcc import providers
        agent = self.agent()
        agent.brains = lambda: {"claude": "ok", "chatgpt": chatgpt}
        turn = assistant.Turn("t", "c", "auto", False, None)
        turn.choice, turn.text, turn.options = choice, "hello there", {"standin": standin}
        keys = {"groq": ["llama-a", "llama-b"], "gemini": ["gemini-pro", "gemini-flash"]}
        with mock.patch.object(codex_brain, "_listed", (time.time(), [{"id": m, "name": m} for m in self.LISTED])), \
                mock.patch.object(providers, "ready", lambda cfg, need_tools=False: ["groq", "gemini"]), \
                mock.patch.object(providers, "choices", lambda cfg, ident, most=2: keys[ident]):
            return [assistant.spec_key(spec) for spec in agent._plan(turn)]

    def test_claude_opus_then_the_smaller_claudes_then_chatgpt_then_the_keys(self):
        self.assertEqual(self.plan("opus"), ["claude:opus", "claude:sonnet", "claude:haiku", "chatgpt:default",
                                             "groq:llama-a", "gemini:gemini-pro", "groq:llama-b", "gemini:gemini-flash"])

    def test_a_chatgpt_model_then_the_nearest_ones_then_the_plan_default_then_claude(self):
        self.assertEqual(self.plan("chatgpt:gpt-6.2-sol"), ["chatgpt:gpt-6.2-sol", "chatgpt:gpt-6.2-astra", "chatgpt:gpt-6.1-terra", "chatgpt:default",
                                                            "claude:sonnet", "claude:haiku", "groq:llama-a", "gemini:gemini-pro", "groq:llama-b", "gemini:gemini-flash"])

    def test_a_gemini_model_then_geminis_own_then_claude_and_chatgpt_then_other_keys(self):
        self.assertEqual(self.plan("gemini:gemini-3-ultra"), ["gemini:gemini-3-ultra", "gemini:gemini-pro", "gemini:gemini-flash", "claude:sonnet", "claude:haiku",
                                                              "chatgpt:default", "groq:llama-a", "groq:llama-b"])

    def test_without_stand_ins_the_accounts_signed_in_with_are_still_tried(self):
        self.assertEqual(self.plan("opus", standin=False), ["claude:opus", "claude:sonnet", "claude:haiku", "chatgpt:default"])
        self.assertEqual(self.plan("gemini:gemini-3-ultra", standin=False, chatgpt=False), ["gemini:gemini-3-ultra", "gemini:gemini-pro", "gemini:gemini-flash",
                                                                                            "claude:sonnet", "claude:haiku"])

    def test_a_refused_model_rests_alone(self):
        refused = "The 'gpt-9' model is not supported when using Codex with a ChatGPT account."
        self.assertTrue(codex_brain.REFUSED_MODEL.search(refused))
        self.assertFalse(codex_brain.REFUSED_MODEL.search("You've hit your usage limit. Try again at 1:10 AM."))
        agent = self.agent()
        session = mock.Mock(spec=["spec"]); session.spec = ("api", "chatgpt", "gpt-9")
        with mock.patch.object(agent, "_end"):
            agent._cooled(assistant.Turn("t", "c", "auto", False, None), session, {"error": refused, "limit": "trouble", "until": None, "model_problem": True})
        self.assertIn("api:chatgpt:gpt-9", agent.cool)
        self.assertNotIn("api:chatgpt", agent.cool, "the plan's other ChatGPT models can still answer")
        self.assertIn("api:chatgpt:gpt-9", agent.resting())

    def test_the_menu_lists_the_models_codex_shows(self):
        listing = json.dumps({"models": [{"slug": "gpt-b", "display_name": "GPT B", "visibility": "list", "priority": 2},
                                         {"slug": "gpt-hidden", "display_name": "Hidden", "visibility": "hide", "priority": 1},
                                         {"slug": "gpt-a", "display_name": "GPT A", "visibility": "list", "priority": 1},
                                         {"slug": "bad slug; rm", "display_name": "x", "visibility": "list", "priority": 0}]})
        done = mock.Mock(stdout=listing)
        with mock.patch.object(codex_brain, "_listed", None), mock.patch("jcc.agents.resolve_command", return_value="codex.exe"), \
                mock.patch.object(codex_brain.subprocess, "run", return_value=done) as ran:
            self.assertEqual(codex_brain.models(), [{"id": "gpt-a", "name": "GPT A"}, {"id": "gpt-b", "name": "GPT B"}])
            self.assertEqual(ran.call_args[0][0], ["codex.exe", "debug", "models"])
            self.assertEqual(codex_brain.models_known(), ["gpt-a", "gpt-b"])
        with mock.patch.object(codex_brain, "_listed", None), mock.patch("jcc.agents.resolve_command", return_value=None):
            self.assertEqual(codex_brain.models(), [], "without Codex: only the plan's default is offered")


class TestAccounts(unittest.TestCase):
    def test_a_claude_free_plan_is_told_apart(self):
        free = accounts.read(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "free", "email": "someone@example.com"}), "claude", 0)
        self.assertEqual((free["signed_in"], free["plan"]), (True, "free"))
        self.assertIn("does not include Claude Code", free["note"])
        self.assertNotIn("someone@example.com", json.dumps(free), "the address it is signed in with is never kept")
        pro = accounts.read(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro"}), "claude", 0)
        self.assertEqual((pro["plan"], pro.get("note")), ("pro", None))

    def test_chatgpt_sign_in(self):
        self.assertEqual(accounts.read("Logged in using ChatGPT", "codex", 0), {"signed_in": True, "how": "with your ChatGPT account"})
        self.assertFalse(accounts.read("Not logged in", "codex", 1)["signed_in"])

    def test_install_runs_the_makers_own_installer_and_nothing_else(self):
        # (how it is run, and the sign-in after it: tests/test_accounts.py)
        for ident in ("claude", "codex"):
            for kind in ("windows", "mac"):
                self.assertRegex(accounts.INSTALLERS[ident][kind], r"https://(?:claude\.ai|chatgpt\.com/codex)/install\.(?:ps1|sh)")
        with self.assertRaises(ValueError):
            accounts.install(None, "someone-else")

    def test_claude_is_only_called_off_when_that_is_known(self):
        for seen, off in (({}, False), ({"installed": True, "signed_in": True, "note": ""}, False), ({"installed": True, "signed_in": False}, True),
                          ({"installed": False}, True), ({"installed": True, "signed_in": False, "unread": True}, False), ({"installed": True, "signed_in": True, "note": "free"}, True)):
            with mock.patch.object(accounts, "known", lambda cfg, ident, wait=True, seen=seen: seen):
                self.assertEqual(accounts.claude_off(None), off, seen)

    def test_a_recent_reading_does_not_hold_a_request_up(self):
        accounts._CACHE["codex"] = (time.time(), {"signed_in": True, "how": "with your ChatGPT account"})
        try:
            with mock.patch.object(accounts, "_run", side_effect=AssertionError("read again")):
                self.assertTrue(accounts.chatgpt_ready(None))
        finally:
            accounts._CACHE.pop("codex", None)


class TestFindingCodex(unittest.TestCase):
    @unittest.skipUnless(os.name == "nt", "the Windows install places")
    def test_the_official_installers_place_is_known(self):
        with tempfile.TemporaryDirectory() as home:
            exe = Path(home) / "Programs/OpenAI/Codex/bin/codex.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"MZ")
            agents.resolve_command.cache_clear()
            try:
                with mock.patch.dict(os.environ, {"LOCALAPPDATA": home, "APPDATA": home}), mock.patch.object(agents.shutil, "which", lambda name: None):
                    self.assertEqual(agents.resolve_command("codex"), str(exe))
            finally:
                agents.resolve_command.cache_clear()


if __name__ == "__main__":
    unittest.main()


# ------------------------------------------------------------------------------------------------ a Codex kept open
import queue          # noqa: E402 - only the stand-in below needs it


class FakeServer:
    """`codex app-server`: JSON lines in on stdin, answers and news out on stdout, for as long as it is kept open."""

    def __init__(self, turns=(), servers=None, deaf=()):
        self.out, self.got, self.dead, self.pid, self.argv, self.kw = queue.Queue(), [], False, 0, [], {}
        self.stdin = self.stdout = self
        self.turns, self.deaf, self.total = list(turns), set(deaf), {"inputTokens": 0, "cachedInputTokens": 0, "outputTokens": 0}
        self.servers = servers if servers is not None else [{"name": "jarvis", "runtimeStatus": "connected", "tools": {"open_app": {}}},
                                                            {"name": "node_repl", "runtimeStatus": "disabled", "tools": {}}]

    # ---- what JARVIS writes
    def write(self, text):
        message = json.loads(text)
        self.got.append(message)
        method, ident = message.get("method"), message.get("id")
        if method in self.deaf or self.dead:
            return
        if method == "initialize":
            self.say(id=ident, result={"userAgent": "fake"})
        elif method == "thread/start":
            self.say(method="thread/started", params={"thread": {"id": "th1"}})
            self.say(id=ident, result={"thread": {"id": "th1"}, "model": "gpt-test"})
        elif method == "mcpServerStatus/list":
            self.say(id=ident, result={"data": self.servers, "nextCursor": None})
        elif method == "turn/start":
            self.say(id=ident, result={"turn": {"id": "turn"}})
            (self.turns.pop(0) if self.turns else lambda server: server.answer("Okay."))(self)

    def flush(self):
        pass

    # ---- what it says
    def __iter__(self):
        while True:
            line = self.out.get()
            if line is None:
                return
            yield line

    def say(self, **message):
        self.out.put(json.dumps(message) + "\n")

    def news(self, method, **params):
        self.say(method=method, params={"threadId": "th1", "turnId": "turn", **params})

    def answer(self, *pieces, tool=None, used=(5000, 4000, 30), status="completed", error=None):
        if tool:
            item = {"id": "i0", "type": "mcpToolCall", "server": "jarvis", "tool": tool[0], "arguments": tool[1]}
            self.news("item/started", item=item)
            self.news("item/completed", item=item)
        for piece in pieces:
            self.news("item/agentMessage/delta", itemId="m1", delta=piece)
        if pieces:
            self.news("item/completed", item={"id": "m1", "type": "agentMessage", "text": "".join(pieces)})
        for key, more in zip(self.total, used):
            self.total[key] += more
        self.news("thread/tokenUsage/updated", tokenUsage={"total": dict(self.total), "last": {}})
        self.news("turn/completed", turn={"id": "turn", "status": status, "error": error})

    def poll(self):
        return 0 if self.dead else None

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.dead = True
        self.out.put(None)


class Both:
    """Hands out the Codex that is kept open, and Codexes run once for a request, and keeps them."""

    def __init__(self, *servers, once=()):
        self.servers, self.once, self.kept, self.ran = list(servers), Codexes(*once), [], []

    def __call__(self, argv, **kw):
        if argv[1] != "app-server":
            proc = self.once(argv, **kw)
            self.ran.append(proc)
            return proc
        proc = self.servers.pop(0)
        proc.argv, proc.kw = argv, kw
        self.kept.append(proc)
        return proc


def texts(events):
    return [e["event"]["delta"]["text"] for e in events if e.get("type") == "stream_event" and e["event"].get("delta", {}).get("type") == "text_delta"]


class TestTheCodexThatIsKeptOpen(AssistantCase):
    def setUp(self):
        super().setUp()
        for name, stand_in in (("_end", lambda proc: proc and proc.kill()), ("own_servers", lambda home=None: ["node_repl"])):
            patch = mock.patch.object(codex_brain, name, stand_in)       # (never the real taskkill, never the owner's real Codex settings)
            patch.start()
            self.addCleanup(patch.stop)

    def session(self, both, **kw):
        session = codex_brain.CodexSession(self.cfg, "default", "You are JARVIS.", "abc123", 1234, "secret-helper-key", True, exe="codex.exe", popen=both, live=True, **kw)
        self.addCleanup(session.close)
        return session

    def test_what_a_talker_never_uses_is_left_out_only_where_this_codex_knows_the_setting(self):
        exe = Path(tempfile.mkdtemp(prefix="jcc-codex-exe-")) / "codex.exe"
        exe.write_text("one", "utf-8")
        tried, unknown = [], []

        def takes(_exe, settings):
            tried.append(tuple(settings))
            return not any(name in setting for name in unknown for setting in settings)

        with mock.patch.object(codex_brain, "_takes", takes):
            line = " ".join(codex_brain.command(str(exe), Path("i.md"), Path("."), python="python.exe"))
            for part in ("skills.include_instructions=false", 'direct_only_tool_namespaces=["mcp__jarvis"]', "agents.enabled=false"):
                self.assertIn(part, line)
            self.assertIn("skills.include_instructions=false", " ".join(codex_brain.server_command(str(exe), [], python="python.exe")))
            self.assertIn('["mcp__accounts"]', " ".join(codex_brain.lean(str(exe), "accounts")))
            self.assertNotIn("project_doc", " ".join(codex_brain.lean(str(exe), skip=("project_doc",))))
            self.assertEqual(len(tried), 1, "one try for each version of Codex")
            unknown.append("sleep_tool")
            exe.write_text("a newer one", "utf-8")
            line = " ".join(codex_brain.lean(str(exe)))
            self.assertNotIn("sleep_tool", line, "a setting this Codex refuses would stop ChatGPT altogether")
            self.assertIn("skills.include_instructions=false", line)

    def test_a_codex_that_cannot_be_tried_runs_as_before(self):
        self.assertEqual(codex_brain.lean("no-such-codex.exe"), [])
        exe = Path(tempfile.mkdtemp(prefix="jcc-codex-exe-")) / "codex.exe"
        exe.write_text("x", "utf-8")
        with mock.patch.object(codex_brain, "_takes", side_effect=subprocess.TimeoutExpired("codex", 10)) as tried:
            self.assertEqual(codex_brain.lean(str(exe)), [])
            self.assertEqual(codex_brain.lean(str(exe)), [])
            self.assertEqual(tried.call_count, 1, "a Codex that hangs is not waited for again with every request")

    def test_it_runs_with_the_same_limits_and_the_owners_own_tool_servers_switched_off(self):
        line = " ".join(codex_brain.server_command("codex.exe", ["node_repl", "chrome-devtools"], python="python.exe"))
        for part in ("codex.exe app-server", "features.shell_tool=false", "features.plugins=false", "features.computer_use=false", 'approval_policy="never"',
                     'mcp_servers.jarvis.default_tools_approval_mode="approve"', "mcp_servers.node_repl.enabled=false", "mcp_servers.chrome-devtools.enabled=false"):
            self.assertIn(part, line)
        self.assertNotIn("exec", line.split())
        self.assertNotIn("model_instructions_file", line, "its instructions are given with the conversation")

    def test_the_owners_tool_servers_are_read_by_name_only(self):
        home = Path(tempfile.mkdtemp(prefix="jcc-codex-home-"))
        self.assertEqual(REAL_OWN(home), [], "no settings of their own: nothing to switch off")
        (home / "config.toml").write_text('[mcp_servers.node_repl]\ncommand = "node"\n[mcp_servers.jarvis]\ncommand = "x"\n[mcp_servers.my-notes.env]\nKEY = "secret"\n', "utf-8")
        self.assertEqual(REAL_OWN(home), ["node_repl", "my-notes"])
        (home / "config.toml").write_text('[mcp_servers."odd name; rm"]\ncommand = "node"\n', "utf-8")
        self.assertIsNone(REAL_OWN(home), "a name that cannot be switched off safely: no Codex is kept open")
        (home / "config.toml").write_text("not [toml", "utf-8")
        self.assertIsNone(REAL_OWN(home))

    def test_one_codex_answers_the_whole_talk_word_by_word(self):
        server = FakeServer([lambda s: s.answer("Opened ", "it.", tool=("open_app", {"name": "Notepad"})), lambda s: s.answer("You asked ", "for Notepad.")])
        both = Both(server)
        session = self.session(both)
        first = list(session.events("[typed] open notepad"))
        self.assertEqual(texts(first), ["Opened ", "it."], "said as it is written, not when it is complete")
        starts = [e["event"]["content_block"] for e in first if e.get("type") == "stream_event" and e["event"]["type"] == "content_block_start"]
        self.assertEqual(starts, [{"type": "tool_use", "name": "mcp__jarvis__open_app"}])
        self.assertEqual(first[-1], {"type": "result", "is_error": False, "result": "Opened it.", "usage": {"input": 5000, "cached": 4000, "output": 30}})
        second = list(session.events("[spoken] what did I ask?"))
        self.assertEqual(second[-1]["result"], "You asked for Notepad.")
        self.assertEqual(second[-1]["usage"], {"input": 5000, "cached": 4000, "output": 30}, "each request's own numbers, not the running total")
        self.assertEqual((len(both.kept), len(both.ran)), (1, 0), "one Codex for both, and none started for a request")
        asked = [m["params"] for m in server.got if m.get("method") == "turn/start"]
        self.assertEqual([a["input"][0]["text"] for a in asked], ["[typed] open notepad", "[spoken] what did I ask?"], "it remembers the talk itself")
        self.assertEqual([a["effort"] for a in asked], ["medium", "low"], "little thinking before something said out loud")
        started = next(m["params"] for m in server.got if m.get("method") == "thread/start")
        self.assertEqual((started["baseInstructions"], started["approvalPolicy"], started["sandbox"], started["ephemeral"]), ("You are JARVIS.", "never", "read-only", True))
        self.assertNotIn("secret-helper-key", " ".join(server.argv))
        self.assertEqual(server.kw["env"]["JCC_VOICE_KEY"], "secret-helper-key")

    def test_a_codex_holding_tools_that_are_not_jarvis_is_not_asked_anything(self):
        for servers in ([{"name": "jarvis", "runtimeStatus": "connected", "tools": {}}, {"name": "node_repl", "runtimeStatus": "connected", "tools": {"js": {}}}],
                        [{"name": "jarvis", "runtimeStatus": "connected", "tools": {}}, {"name": "slow", "runtimeStatus": "starting", "tools": {}}]):
            server = FakeServer(servers=servers)
            both = Both(server, once=((answer("The old way."),),))
            session = self.session(both)
            self.assertEqual(list(session.events("[typed] hello"))[-1]["result"], "The old way.")
            self.assertFalse([m for m in server.got if m.get("method") == "turn/start"], "not a word reached it")
            self.assertTrue(server.dead)
            self.assertIn("--ignore-user-config", both.ran[0].argv, "the request ran the way that leaves the owner's settings out")
            self.assertIsNone(session.open)

    def test_a_codex_that_cannot_be_started_or_goes_quiet_at_the_start_means_the_old_way(self):
        with mock.patch.object(codex_brain, "STARTING", 0.3):
            both = Both(FakeServer(deaf={"thread/start"}), once=((answer("Still answered."),),))
            session = self.session(both)
            self.assertEqual(list(session.events("[typed] hello"))[-1]["result"], "Still answered.")

    def test_if_it_stops_before_answering_the_request_is_asked_the_old_way_with_the_talk_so_far(self):
        server = FakeServer([lambda s: s.answer("Four."), lambda s: s.kill()])
        both = Both(server, once=((answer("Forty."),),))
        session = self.session(both)
        list(session.events("[spoken] two plus two"))
        events = list(session.events("[spoken] times ten"))
        self.assertEqual(events[-1]["result"], "Forty.")
        self.assertIn("User: [spoken] two plus two", both.ran[0].stdin.kept)
        self.assertIn("You: Four.", both.ran[0].stdin.kept)
        self.assertTrue(both.ran[0].stdin.kept.endswith("[spoken] times ten"))

    def test_if_it_stops_part_of_the_way_through_the_owner_is_told_and_nothing_is_done_twice(self):
        def half(server):
            server.news("item/started", item={"id": "i0", "type": "mcpToolCall", "server": "jarvis", "tool": "send_email", "arguments": {"to": "a@example.com"}})
            server.kill()

        both = Both(FakeServer([half]), once=((answer("Sent again!"),),))
        session = self.session(both)
        events = list(session.events("[typed] send it"))
        self.assertTrue(events[-1]["is_error"])
        self.assertEqual(both.ran, [], "a request that had begun to act is never run a second time by itself")
        self.assertEqual(list(session.events("[typed] did it go?"))[-1]["result"], "Sent again!", "the next request is answered the old way")

    def test_what_codex_asks_its_client_is_refused_and_a_failed_request_says_why(self):
        def asks(server):
            server.say(id=77, method="item/commandExecution/requestApproval", params={"threadId": "th1", "command": "rm"})
            server.answer(status="failed", error={"message": "The 'gpt-x' model is not supported when using Codex with a ChatGPT account."})

        server = FakeServer([asks])
        session = self.session(Both(server))
        events = list(session.events("[typed] hello"))
        self.assertEqual((events[-1]["is_error"], events[-1]["model_problem"]), (True, True))
        refused = [m for m in server.got if m.get("id") == 77]
        self.assertTrue(refused and "error" in refused[0] and "result" not in refused[0])

    def test_closing_the_conversation_ends_its_codex(self):
        server = FakeServer()
        session = self.session(Both(server))
        list(session.events("[typed] hello"))
        session.close()
        self.assertTrue(server.dead)
        self.assertEqual(list(session.events("[typed] more")), [])

    def test_a_stand_in_for_codex_is_never_kept_open_by_itself(self):
        session = codex_brain.CodexSession(self.cfg, "default", "x", "id", 1, "k", True, exe="codex.exe", popen=Codexes())
        self.assertIsNone(session.open)


REAL_OWN = codex_brain.own_servers
