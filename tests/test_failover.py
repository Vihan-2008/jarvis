"""When an AI account runs out part of the way through a task (jcc/failover.py): a model as able carries on at once, a weaker
one only when the owner says so, and otherwise the task waits for the limit to reset. Fake Claude, fake stand-in service."""
import json
import os
import threading
import time
import unittest

from jcc import assistant, config, failover, job_control, permissions, providers, secrets
from jcc.jobrunner import record, run_job
from jcc.vault import Vault, parse_frontmatter
from tests.helpers import EngineTestCase
from tests.test_brain import LIMIT, BrainCase
from tests.test_projects import make_repo, overrides


class TestTiers(unittest.TestCase):
    def test_models_are_put_in_tiers_by_family(self):
        top = [("claude", "opus"), ("claude", "fable"), ("chatgpt", "gpt-6.2-astra"), ("codex", "gpt-6-astra"), ("grok", "grok-4.7"),
               ("xai", "grok-4.6"), ("gemini", "gemini-3-pro"), ("openai", "gpt-5.5"), ("openai", "gpt-6-pro")]
        mid = [("claude", "sonnet"), ("chatgpt", "gpt-6.2-sol"), ("codex", "gpt-6.1-terra"), ("grok", "grok-4.7-build-fast"),
               ("gemini", "gemini-flash-latest"), ("groq", "openai/gpt-oss-120b"), ("deepseek", "deepseek-chat"), ("openai", "gpt-4o")]
        fast = [("claude", "haiku"), ("codex", "gpt-6-luna"), ("openai", "gpt-6-mini"), ("openai", "gpt-5-nano"), ("groq", "openai/gpt-oss-20b"),
                ("gemini", "gemini-2.5-flash-lite"), ("ollama", "llama3.2:3b"), ("mistral", "mistral-small-latest")]
        for level, rows in ((failover.TOP, top), (failover.MID, mid), (failover.FAST, fast)):
            for provider, model in rows:
                self.assertEqual(failover.tier(provider, model), level, (provider, model))

    def test_a_model_whose_strength_is_not_known_is_never_taken_for_an_equal(self):
        self.assertEqual(failover.tier("chatgpt", "default"), failover.MID, "the go-to model the ChatGPT plan gives: not taken for a frontier one")
        self.assertEqual(failover.tier("custom", "my-house-model"), failover.UNKNOWN)
        choice = failover.choose(("claude", "haiku"), [("api", "custom", "my-house-model")])
        self.assertEqual(choice.action, "ask", "even for the lightest model, an unknown one is asked about")


class TestTellingLimitsApart(unittest.TestCase):
    def test_a_used_up_allowance(self):
        now = 1_000_000.0
        for text in (LIMIT, "Claude AI usage limit reached|1765000000", "You've hit your weekly limit", "Opus limit reached, resets Mon 9am",
                     "You exceeded your current quota, please check your plan and billing details.", "429 RESOURCE_EXHAUSTED: quota exceeded"):
            self.assertEqual(failover.classify(text, None, now), "usage", text)
        self.assertEqual(failover.classify("Too many requests", now + 3 * 3600, now), "usage", "a wait of hours is a used-up allowance")

    def test_a_moment_s_slow_down_is_not(self):
        now = 1_000_000.0
        for text, until in (("429 Too Many Requests", None), ("Rate limit reached for model gpt-oss-120b in tokens per minute. Please try again in 12s.", now + 12),
                            ("API Error: 529 Overloaded", None), ("rate_limit_error: please slow down", now + 40)):
            self.assertEqual(failover.classify(text, until, now), "transient", text)
        self.assertEqual(failover.classify("The file was not found.", None, now), "")


class TestChoosing(unittest.TestCase):
    def test_the_closest_able_model_is_taken_at_once(self):
        candidates = [("api", "groq", "openai/gpt-oss-20b"), ("api", "chatgpt", "gpt-6.2-sol"), ("api", "chatgpt", "gpt-6.2-astra"), ("api", "xai", "grok-4.7")]
        key = lambda c: (c[1], c[2])
        choice = failover.choose(("claude", "opus"), candidates, key)
        self.assertEqual((choice.action, choice.to), ("switch", ("api", "chatgpt", "gpt-6.2-astra")), "the first of the same tier, in the caller's order")
        choice = failover.choose(("claude", "sonnet"), candidates, key)
        self.assertEqual(choice.to, ("api", "chatgpt", "gpt-6.2-sol"), "the same tier before a stronger (and costlier) one")
        choice = failover.choose(("claude", "haiku"), candidates[1:], key)
        self.assertEqual(choice.to, ("api", "chatgpt", "gpt-6.2-sol"), "nothing as light: the nearest stronger one")

    def test_only_weaker_ones_means_asking_about_the_best_of_them(self):
        key = lambda c: (c[1], c[2])
        choice = failover.choose(("claude", "opus"), [("api", "groq", "openai/gpt-oss-20b"), ("api", "groq", "openai/gpt-oss-120b")], key)
        self.assertEqual((choice.action, choice.to, choice.to_tier), ("ask", ("api", "groq", "openai/gpt-oss-120b"), failover.MID))
        self.assertEqual(failover.choose(("claude", "opus"), []).action, "wait")


class FailoverCase(BrainCase):
    def ask_answer(self, agent, approve):
        waiting = self.answer(agent, approve)
        self.assertEqual(waiting["kind"], "switch")
        return waiting


class TestRunningOutInAChat(FailoverCase):
    def test_a_model_as_able_carries_on_at_once_and_the_owner_is_told_which(self):
        secrets.store("ai-xai", "xai-test-key-000000000000000000")
        providers._models["xai"] = (time.time(), ["grok-4.7", "grok-4.7-build-fast"])
        try:
            assistant.configure(self.cfg, {"model": "opus"})
            agent = self.agent([[("text", "Working on it. "), ("limit", LIMIT)]])
            self.replies = [[{"text": "Here is the plan."}]]
            agent.say("plan the launch")
            events = self.finish(agent)
        finally:
            secrets.delete("ai-xai")
        self.assertEqual(events[-1]["status"], "done")
        self.assertEqual((self.asked[0]["service"], self.asked[0]["model"]), ("xai", "grok-4.7"), "Grok's frontier model, not Groq's open one first")
        notice = next(e for e in events if e["k"] == "notice")
        self.assertEqual(notice["text"], "Claude has reached its limit. Grok grok-4.7 is finishing this.")
        self.assertIsNone(agent.poll(0)["confirm"], "nothing was asked")
        self.assertIn('It had said so far: "Working on it."', self.asked[0]["messages"][-1]["content"], "it carries on from where Claude stopped")

    def test_only_a_weaker_model_left_asks_and_a_yes_switches_for_the_rest_of_the_chat(self):
        assistant.configure(self.cfg, {"model": "opus"})
        agent = self.agent([[("limit", LIMIT)]])
        self.replies = [[{"text": "Drafted."}], [{"text": "Shortened."}]]
        info = agent.say("draft the board report", spoken=True)
        asked = self.ask_answer(agent, True)
        self.assertEqual(asked["question"], "Claude has reached its limit. Switch to Groq gpt-oss-120b to finish this?")
        self.assertEqual(asked["yes"], "Switch to Groq gpt-oss-120b")
        self.assertRegex(asked["no"], r"^Wait until .*\d{1,2}:\d{2} [ap]m$")
        self.assertIn("less capable", asked["say"])
        events = self.finish(agent)
        self.assertEqual((events[-1]["status"], events[-1]["text"]), ("done", "Drafted."))
        self.assertEqual(self.asked[0]["model"], "openai/gpt-oss-120b", "the best of the weaker ones")
        self.assertEqual(next(e["text"] for e in events if e["k"] == "notice"), "Groq gpt-oss-120b is finishing this.", "the owner has just said switch: why is not said again")
        # The next request in that chat goes to the same model without asking again.
        before = agent.poll(0)["next"]
        agent.say("make it shorter", info["chat"], spoken=True)
        later = self.finish(agent, before)
        self.assertEqual(later[-1]["text"], "Shortened.")
        self.assertFalse([e for e in later if e["k"] in ("confirm", "notice")], "neither asked nor told again")
        # Once Claude has reset, the chat is Claude's again.
        agent.cool.clear()
        agent.limited.clear()
        self.procs[0].scripts = []
        self.assertEqual(agent._limited_until(("claude", "opus")), 0.0)

    def test_choosing_to_wait_carries_on_with_claude_itself_after_the_reset(self):
        assistant.configure(self.cfg, {"model": "opus"})
        agent = self.agent([[("limit", LIMIT)]], [[("text", "Here it is, from Claude.")]])
        info = agent.say("write the essay")
        self.ask_answer(agent, False)
        events = self.finish(agent)
        self.assertEqual(events[-1]["status"], "paused")
        self.assertRegex(events[-1]["text"], r"^Claude has reached its limit, so this is paused\. Its limit resets at .+\. I will carry on with it by myself then\.$")
        self.assertEqual(self.asked, [], "the weaker model was not used")
        saved = json.loads((self.cfg.state_dir / "assistant-waiting.json").read_text("utf-8"))
        self.assertEqual(saved[0]["for"], ["claude", "opus"])
        self.assertEqual(agent.resume_check(now=True), 0, "Groq is free, but it waits for Claude, as the owner chose")
        # Another request in the same chat while Claude is out waits too, without asking again.
        before = agent.poll(0)["next"]
        agent.say("and a title for it", info["chat"])
        later = self.finish(agent, before)
        self.assertEqual(later[-1]["status"], "paused")
        self.assertFalse([e for e in later if e["k"] == "confirm"])
        # Claude is back: the first request is carried on with by Claude itself.
        agent.cool.clear()
        agent.limited.clear()
        before = agent.poll(0)["next"]
        self.assertGreaterEqual(agent.resume_check(now=True), 1)
        done = self.finish(agent, before)
        self.assertIn("Here it is, from Claude.", [e.get("text") for e in done if e["k"] == "done"])
        self.assertEqual(self.asked, [])

    def test_no_answer_counts_as_waiting(self):
        assistant.configure(self.cfg, {"model": "opus"})
        agent = self.agent([[("limit", LIMIT)]])
        original = agent.ask_owner
        agent.ask_owner = lambda *a, **k: original(*a, **{**k, "timeout": 0.2})
        agent.say("write the essay")
        events = self.finish(agent)
        self.assertEqual(events[-1]["status"], "paused")
        self.assertEqual(self.asked, [])

    def test_a_moment_s_slow_down_tries_the_same_model_again(self):
        assistant.configure(self.cfg, {"model": "opus"})
        agent = self.agent([[("limit", "API Error: 429 Too Many Requests")]])
        agent.say("hello")
        events = self.finish(agent, seconds=10)
        self.assertEqual(events[-1]["status"], "done")
        self.assertEqual(self.asked, [], "no stand-in was brought in for a moment's slow down")
        self.assertIsNone(agent.poll(0)["confirm"])
        self.assertEqual(len(self.procs[0].sent), 2, "the same Claude was asked again")


if __name__ == "__main__":
    unittest.main()


class TestALineThatHangs(FailoverCase):
    """Claude has reached its limit while the internet hangs: nothing fails, nothing answers. The lists of models of the
    other connected services were read one after another, 20 seconds each, before the next AI was asked anything."""

    def setUp(self):
        super().setUp()
        from unittest import mock
        self.asked_for, self.let_go = [], threading.Event()

        def hangs(cfg, ident, path, body=None, timeout=30.0):
            self.asked_for.append(ident)
            self.let_go.wait(20)
            raise providers.ProviderError(f"{ident} could not be reached.")
        for patch in (mock.patch.object(providers, "_open", hangs), mock.patch.object(providers, "_failed", {}), mock.patch.object(providers, "_reading", {}),
                      mock.patch.object(providers, "LIST_WAIT", 0.6), mock.patch.object(providers.lists_soon, "__defaults__", (0.6,))):
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self._let_go)
        for name in map(providers.key_name, ("xai", "openai", "mistral")):
            secrets.store(name, name + "-test-key-0000000000000000")
            self.addCleanup(secrets.delete, name)
        assistant.configure(self.cfg, {"model": "opus"})

    def _let_go(self):
        self.let_go.set()
        for worker in list(providers._reading.values()):
            worker.join(5)

    def test_the_next_ai_is_not_held_up_by_the_lists_of_the_others(self):
        agent = self.agent([[("limit", LIMIT)]])
        began = time.time()
        agent.say("plan the launch")
        asked = self.ask_answer(agent, True)
        self.assertLess(time.time() - began, 3.5, "all lists together, not one after another")
        self.assertEqual(asked["question"], "Claude has reached its limit. Switch to Groq gpt-oss-120b to finish this?")
        self.assertEqual(self.finish(agent)[-1]["status"], "done")
        self.assertTrue({"xai", "openai", "mistral"} <= set(self.asked_for))
        self.assertEqual(len(self.asked_for), len(set(self.asked_for)), "no list is asked for twice at a time")

    def test_a_list_kept_on_disk_or_an_old_one_is_used_at_once_and_read_again_beside_it(self):
        old = time.time() - 86400
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (self.cfg.state_dir / "ai-models.json").write_text(json.dumps({"xai": {"at": old, "models": ["grok-4.7"]}}), "utf-8")
        providers._models["openai"] = (old, ["gpt-6-mini"])
        providers._models["mistral"] = (time.time(), ["mistral-small-latest"])
        began = time.time()
        providers.lists_soon(self.cfg, ["xai", "openai", "mistral"])
        self.assertLess(time.time() - began, 0.4, "nothing is waited for")
        self.assertEqual((providers.choices(self.cfg, "xai"), providers.choices(self.cfg, "openai")), (["grok-4.7"], ["gpt-6-mini"]))
        until = time.time() + 3
        while len(self.asked_for) < 2 and time.time() < until:
            time.sleep(0.02)
        self.assertEqual(sorted(self.asked_for), ["openai", "xai"], "the old ones are read again, the new one is not")


class FailingOverJob(EngineTestCase):
    """A real coding job with the stand-in agents: Claude (on Opus) runs out of allowance part of the way through."""

    def setUp(self):
        super().setUp()
        self.repo = make_repo(self.tmp)
        self.rid = time.strftime("%Y%m%d-%H%M%S-") + os.urandom(2).hex()

    def tearDown(self):
        for name in ("CLAUDE", "CODEX"):
            os.environ.pop("FAKEAGENT_MODE_" + name, None)
        super().tearDown()

    def setup_job(self, codex_model):
        settings = overrides(self.repo, ("claude", "codex"))
        settings["agents"]["claude"]["models"] = {level: "opus" for level in ("small", "medium", "large")}
        settings["agents"]["codex"]["models"] = {level: codex_model for level in ("small", "medium", "large")}
        self.cfg = config.load(settings)
        self.work = self.cfg.jobs_root / self.rid
        self.work.mkdir(parents=True, exist_ok=True)
        self.spec = {"id": self.rid, "kind": "job", "task": "fix the stop-loss in the trading bot", "project": "trading", "prefer": None,
                     "level": "medium", "vault": str(self.vault), "timeout_minutes": 2}

    def run_it(self, claude="limit", codex="edit"):
        os.environ["FAKEAGENT_MODE_CLAUDE"], os.environ["FAKEAGENT_MODE_CODEX"] = claude, codex
        res = run_job(self.cfg, self.spec, self.work)
        record(self.cfg, self.spec, self.work, res, 1.0)
        return res

    def note(self):
        return parse_frontmatter(Vault(self.cfg.vault).read(f"Jobs/{self.rid}.md"))[0]

    def test_a_model_as_able_on_another_account_finishes_the_job_without_asking(self):
        self.setup_job("gpt-6-astra")
        res = self.run_it()
        self.assertEqual(res.status, "done", res.merge_note)
        self.assertEqual([(a["agent"], a["model"]) for a in res.attempts], [("claude", "opus"), ("codex", "gpt-6-astra")])
        from jcc import activity
        said = [e["message"] for e in activity.events(self.cfg, self.rid) if e["stage"] == "switching"]
        self.assertTrue(any(m.startswith("Claude has reached its limit.") and m.endswith("is finishing this job.") for m in said), said)

    def test_every_agent_at_its_limit_leaves_the_job_waiting_and_says_when_it_carries_on(self):
        self.setup_job("gpt-6-astra")
        res = self.run_it(codex="limit")
        self.assertEqual(res.status, "queued", res.log)
        self.assertRegex(res.merge_note, r"^Every coding agent that can do this has reached its usage limit\. The work so far is kept, and the job carries on by itself (at about .+|when one is available again)\.$")

    def test_only_a_weaker_model_left_asks_and_a_switch_carries_the_job_on(self):
        self.setup_job("gpt-6-luna")
        res = self.run_it()
        self.assertEqual((res.status, res.asked), ("needs_approval", True))
        self.assertEqual([a["agent"] for a in res.attempts], ["claude"], "the weaker model was not started")
        self.assertIn("Claude has reached its limit. Switch this job to", job_control.question(self.cfg, self.rid))
        card = permissions._switching(self.cfg, self.rid)
        self.assertTrue(card["yes"].startswith("Switch to ") and card["no"].startswith("Wait until "), card)
        self.assertEqual(job_control.answer(self.cfg, self.rid, True), {"status": "queued", "answered": "yes"})
        self.assertFalse((self.work / job_control.ANSWER).exists(), "switching is not a yes to anything the agent may do")
        self.assertIsNone(permissions._switching(self.cfg, self.rid))
        res = self.run_it()
        self.assertEqual(res.status, "done", res.merge_note)
        self.assertEqual(res.attempts[-1]["agent"], "codex")
        self.assertNotIn("<owner-answer>", (self.work / "TASK.md").read_text("utf-8"))

    def test_choosing_to_wait_holds_the_job_until_the_reset(self):
        self.setup_job("gpt-6-luna")
        self.run_it()
        self.assertEqual(job_control.answer(self.cfg, self.rid, False), {"status": "queued", "answered": "no"})
        note = self.note()
        self.assertEqual(note["status"], "queued", "waiting, not cancelled")
        self.assertGreater(float(note["not_before"]), time.time() + 4 * 3600, "until Claude's limit resets (in five hours)")
        self.assertEqual(failover.job_state(self.work).get("wait", {}).get("to"), ["codex", "gpt-6-luna"])


class TestEveryAIRunsOut(FailoverCase):
    """Not only Claude: ChatGPT, Grok or any service with a key that runs out is carried on with the same way."""

    def with_accounts(self, agent, claude, chatgpt, *scripts):
        from tests.test_codex_brain import Codexes
        agent.brains = lambda: {"claude": claude, "chatgpt": chatgpt}
        self.codexes = Codexes(*scripts)
        agent.codex_with = {"exe": "codex.exe", "popen": self.codexes}
        return agent

    def test_a_reset_days_away_is_read(self):
        said = "You've hit your usage limit. Upgrade to Pro to continue using Codex, or try again in 3 days 4 hours."
        self.assertEqual(assistant.limit_until(said, now=1000.0), 1000.0 + 3 * 86400 + 4 * 3600)
        self.assertEqual(failover.classify(said, assistant.limit_until(said)), "usage")

    def test_chatgpt_running_out_is_carried_on_by_claude_opus(self):
        from unittest import mock
        from jcc import codex_brain
        out = "You've hit your usage limit. Upgrade to Pro to continue using Codex, or try again in 3 days 4 hours."
        failed = [{"type": "thread.started", "thread_id": "t1"}, {"type": "turn.started"},
                  {"type": "error", "message": out}, {"type": "turn.failed", "error": {"message": out}}]
        agent = self.with_accounts(self.agent([[("text", "From Claude Opus.")]]), "ok", True, (failed,))
        with mock.patch.object(codex_brain, "_listed", (time.time(), [])):
            agent.say("plan the launch", model="chatgpt:gpt-6.2-astra")
            events = self.finish(agent)
        self.assertEqual((events[-1]["status"], events[-1]["text"]), ("done", "From Claude Opus."))
        argv = self.procs[0].argv
        self.assertEqual(argv[argv.index("--model") + 1], "opus", "as able as GPT-6.2-Astra: not Sonnet, which its plan lists")
        self.assertEqual(next(e["text"] for e in events if e["k"] == "notice"), "ChatGPT has reached its limit. Claude Opus is finishing this.")
        self.assertIsNone(agent.poll(0)["confirm"], "nothing was asked")
        self.assertGreater(agent.limited["api:chatgpt"], time.time() + 3 * 86400, "ChatGPT rests until its own reset, days away")
        self.assertEqual(self.asked, [], "no paid key was used")

    def test_grok_running_out_with_only_a_weaker_one_left_asks_and_waiting_comes_back_to_grok(self):
        from unittest import mock
        secrets.store("ai-xai", "xai-test-key-000000000000000000")          # (the tests' own keys, never the computer's: tests/__init__.py)
        self.addCleanup(secrets.delete, "ai-xai")
        providers._models["xai"] = (time.time(), ["grok-4.7"])
        assistant.configure(self.cfg, {"model": "xai:grok-4.7"})
        agent = self.with_accounts(self.agent(), "free", False)
        self.replies = [providers.ProviderError("Grok has reached its limit: you have used this month's credits. Try again in 2 days.",
                                                limit=True, retry_at=time.time() + 3600, status=429),
                        [{"text": "From Grok, after the reset."}]]
        agent.say("write the essay")
        asked = self.ask_answer(agent, False)
        self.assertEqual(asked["question"], "Grok has reached its limit. Switch to Groq gpt-oss-120b to finish this?")
        self.assertEqual(asked["detail"], "It is less capable than Grok, so the result may not be as good.")
        events = self.finish(agent)
        self.assertEqual(events[-1]["status"], "paused")
        saved = json.loads((self.cfg.state_dir / "assistant-waiting.json").read_text("utf-8"))
        self.assertEqual(saved[0]["for"], ["api", "xai", "grok-4.7"])
        self.assertGreater(saved[0]["until"], time.time() + 86400, "until Grok's own reset, two days away")
        self.assertEqual(agent.resume_check(now=True), 0, "Groq is free, but it waits for Grok, as the owner chose")
        agent.cool.clear()
        agent.limited.clear()
        before = agent.poll(0)["next"]
        self.assertGreaterEqual(agent.resume_check(now=True), 1)
        done = self.finish(agent, before)
        self.assertIn("From Grok, after the reset.", [e.get("text") for e in done if e["k"] == "done"])
        self.assertEqual([(a["service"], a["model"]) for a in self.asked], [("xai", "grok-4.7")] * 2, "Grok, then Grok again: Groq never")

    def test_a_service_having_trouble_is_not_running_out(self):
        assistant.configure(self.cfg, {"model": "groq:openai/gpt-oss-120b"})
        agent = self.agent([[("text", "From Claude.")]])
        trouble = lambda: providers.ProviderError("Groq is having trouble right now. Try again in a moment.", limit=True,
                                                  retry_at=time.time() + 1, status=503)
        self.replies = [trouble() for _ in range(6)]
        agent.say("hello there")
        events = self.finish(agent, seconds=15)
        self.assertEqual((events[-1]["status"], events[-1]["text"]), ("done", "From Claude."))
        self.assertEqual({(a["service"], a["model"]) for a in self.asked}, {("groq", "openai/gpt-oss-120b"), ("groq", "openai/gpt-oss-20b")},
                         "Groq is tried again before Claude takes over")
        self.assertIsNone(agent.poll(0)["confirm"])
        self.assertFalse([e for e in events if "reached its limit" in str(e.get("text"))], "a moment's trouble is not called a limit")
        self.assertEqual(agent.limited, {})
