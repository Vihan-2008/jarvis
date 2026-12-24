"""Several accounts of one AI (jcc/profiles.py): kept apart, chosen by their owner, and never a way around a usage limit."""
import json
import os
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

from jcc import accounts, assistant, codex_brain, profiles, providers, quota, secrets
from jcc.chats import Chats
from jcc.jobs import scrub_env
from jcc.usage import Usage
from tests.helpers import EngineTestCase
from tests.test_brain import LIMIT
from tests.test_carry import CarryCase


class ProfileCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name) / "state"
        self.addCleanup(profiles.activate, profiles._dir or self.dir)
        profiles.activate(self.dir)


class TestTheAccounts(ProfileCase):
    def test_with_one_account_nothing_changes_at_all(self):
        self.assertEqual((profiles.environ(), profiles.snapshot(), profiles.tool_env("claude")), ({}, {}, None))
        self.assertEqual(scrub_env({"PATH": "x", "CLAUDE_CONFIG_DIR": "/own"}), {"PATH": "x", "CLAUDE_CONFIG_DIR": "/own"})
        self.assertEqual(profiles.scoped("claude:opus"), "claude:opus")
        self.assertEqual(profiles.quota_file(self.dir, "claude").name, "quota-claude.json")
        self.assertEqual((providers.key_name("groq"), providers.key_name("xai")), ("groq", "ai-xai"))
        self.assertFalse((self.dir / "ai-accounts.json").exists())

    @unittest.skipUnless(os.name == "nt", "Windows' own list of who may read a folder")
    def test_an_accounts_sign_in_folder_can_be_read_by_its_owner_alone_whatever_the_folder_above_allows(self):
        import subprocess
        self.dir.mkdir(parents=True)
        subprocess.run(["icacls", str(self.dir), "/grant", "*S-1-5-32-545:(OI)(CI)(RX)"], capture_output=True, check=True)      # (every user of this computer may read JARVIS's data here)
        work = profiles.add("claude", "Work")["id"]
        place = self.dir / "ai-accounts" / "claude" / work
        (place / ".credentials.json").write_text("{}", "utf-8")       # (as the tool writes its sign-in, later)
        for one in (place.parent.parent, place, place / ".credentials.json"):
            said = subprocess.run(["icacls", str(one)], capture_output=True, text=True).stdout
            who = [line.replace(str(one), "").strip().split(":(")[0] for line in said.splitlines() if ":(" in line]
            self.assertEqual(len(who), 3, said)
            self.assertNotIn("Users", " ".join(who), said)
        with mock.patch.object(profiles, "only_mine", return_value=False):
            with self.assertRaises(ValueError) as caught:
                profiles.add("claude", "School")
        self.assertIn("private to you", str(caught.exception))
        self.assertEqual([a["name"] for a in profiles.listing("claude") if a["id"]], ["Work"], "an account whose folder could not be made private is not kept")

    def test_each_added_account_has_a_folder_of_its_own_and_no_key_reaches_its_sign_in(self):
        work = profiles.add("claude", "Work")["id"]
        place = self.dir / "ai-accounts" / "claude" / work
        self.assertTrue(place.is_dir())
        if os.name != "nt":
            self.assertEqual(place.stat().st_mode & 0o077, 0, "only its owner can look in")
        self.assertEqual(profiles.environ(), {}, "adding one does not begin to use it")
        profiles.use("claude", work)
        self.assertEqual(profiles.environ(), {"CLAUDE_CONFIG_DIR": str(place)})
        self.assertEqual(scrub_env({"CLAUDE_CONFIG_DIR": "/own"})["CLAUDE_CONFIG_DIR"], str(place))
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-other", "CLAUDE_CODE_OAUTH_TOKEN": "other"}):
            env = profiles.tool_env("claude")
        self.assertEqual((env.get("ANTHROPIC_API_KEY"), env.get("CLAUDE_CODE_OAUTH_TOKEN"), env["CLAUDE_CONFIG_DIR"]), (None, None, str(place)))

    def test_only_where_the_makers_rules_allow_it_and_no_rule_says_switch(self):
        for one in ("openrouter", "cohere"):
            with self.assertRaisesRegex(ValueError, "one account"):
                profiles.add(one, "Work")
        for one in ("own", "ollama", "custom", "nonsense"):
            with self.assertRaises(ValueError):
                profiles.add(one, "Work")
        for ident, rule in profiles.RULES.items():
            self.assertTrue(rule["link"].startswith("https://") and rule["says"], ident)
            self.assertNotIn("automatic", rule)

    def test_names_are_needed_and_told_apart(self):
        profiles.add("claude", "  Work ")
        for bad in ("", "   ", "work", "Main account"):
            with self.assertRaises(ValueError):
                profiles.add("claude", bad)
        profiles.rename("claude", "", "Home")
        self.assertEqual([row["name"] for row in profiles.listing("claude")], ["Home", "Work"])
        self.assertEqual(profiles.name("claude"), "Home")

    def test_removing_one_takes_its_folder_and_only_ever_a_folder_jarvis_made(self):
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        place = profiles.folder("claude", work)
        (place / ".credentials.json").write_text("x")
        profiles.remove("claude", work)
        self.assertFalse(place.exists())
        self.assertEqual((profiles.in_use("claude"), profiles.exists("claude", work)), ("", False))
        with self.assertRaises(ValueError):
            profiles.remove("claude", "")
        for bad in ("../..", "..", "/etc"):
            with self.assertRaises(ValueError):
                profiles.folder("claude", bad)
        other = profiles.add("claude", "Other")["id"]
        away = self.dir.parent / "precious"
        away.mkdir()
        (away / "file").write_text("x")
        profiles.folder("claude", other).rmdir()
        try:
            profiles.folder("claude", other).symlink_to(away, target_is_directory=True)
        except OSError:
            self.skipTest("links cannot be made here")
        with self.assertRaises(ValueError):
            profiles.remove("claude", other)
        self.assertTrue((away / "file").exists())

    def test_a_damaged_list_is_the_first_account_not_an_error(self):
        self.dir.mkdir(parents=True)
        for text in ("{", "[]", '{"more": {"claude": [{"id": "../../x", "name": "Bad"}, 3]}, "in_use": {"claude": "../../x"}}', '{"more": 4, "in_use": []}'):
            (self.dir / "ai-accounts.json").write_text(text)
            self.assertEqual((profiles.environ(), profiles.with_several()), ({}, []), text)

    def test_what_counts_on_one_thread_does_not_reach_another(self):
        import threading
        work = profiles.add("codex", "Work")["id"]
        seen = {}
        with profiles.within({"codex": work}):
            self.assertEqual(profiles.mark("chatgpt"), "@" + work)
            for name, target in (("bare", lambda: seen.update(bare=profiles.current("codex"))), ("kept", profiles.keep(lambda: seen.update(kept=profiles.current("codex"))))):
                thread = threading.Thread(target=target)
                thread.start()
                thread.join()
        self.assertEqual((seen, profiles.current("codex")), ({"bare": "", "kept": work}, ""))


class TestLimitsAndAllowances(ProfileCase):
    def test_a_limit_belongs_to_the_account_that_reached_it(self):
        work, later = profiles.add("claude", "Work")["id"], time.time() + 3600
        store = Usage(self.dir, {})
        self.addCleanup(store.close)
        store.set_cooldown("claude", later)
        store.set_cooldown("api:groq:llama:8b", later)
        with profiles.within({"claude": work}):
            self.assertEqual(store.cooldowns(), {"api:groq:llama:8b": later})
            store.set_cooldown("claude:opus", later)
            self.assertEqual(set(store.cooldowns()), {"claude:opus", "api:groq:llama:8b"})
        self.assertEqual(set(store.cooldowns()), {"claude", "api:groq:llama:8b"})
        self.assertEqual(set(store.cooldowns(every=True)), {"claude", "claude@" + work + ":opus", "api:groq:llama:8b"})

    def test_an_allowance_is_read_with_the_account_it_is_for(self):
        work = profiles.add("codex", "Work")["id"]
        cfg, asked = types.SimpleNamespace(state_dir=self.dir, raw={}), []

        def exchange(argv, initialize, request, match, env=None):
            asked.append((env or {}).get("CODEX_HOME"))
            return {"result": {"rateLimits": {"primary": {"usedPercent": 100, "resetsAt": time.time() + 99}}}}
        with mock.patch.object(quota, "_exchange", exchange), mock.patch.object(quota, "resolve_command", lambda name: name):
            with profiles.within({"codex": work}):
                quota.refresh(cfg, only="codex")
                self.assertTrue(quota.blocked(cfg, "codex"))
        self.assertEqual(asked, [str(profiles.folder("codex", work))])
        self.assertIsNone(quota.blocked(cfg, "codex"), "the first account is not held back by it")


class TestSigningIn(ProfileCase):
    def setUp(self):
        super().setUp()
        self.cfg, self.ran = types.SimpleNamespace(agents={}, state_dir=self.dir), []
        self.signed = set()

        def run(argv, seconds=20, env=None):
            home = (env or {}).get("CODEX_HOME", "")
            self.ran.append((argv[1:], home))
            if argv[-1] == "logout":
                self.signed.discard(home)
            return (0, "Logged in using ChatGPT") if home in self.signed else (1, "Not logged in")
        for patch in (mock.patch.object(accounts, "_program", lambda cfg, ident: "codex" if ident == "codex" else ""), mock.patch.object(accounts, "_run", run)):
            patch.start()
            self.addCleanup(patch.stop)
        accounts._CACHE.clear()
        self.addCleanup(accounts._CACHE.clear)

    def test_each_account_says_for_itself_whether_it_is_signed_in(self):
        self.signed.add("")
        work = accounts.add(self.cfg, "codex", "Work")["id"]
        rows = accounts.several(self.cfg)["codex"]["accounts"]
        self.assertEqual([(row["name"], row["signed_in"], row["in_use"]) for row in rows], [("Main account", True, True), ("Work", False, False)])
        with profiles.within({"codex": work}):
            self.assertFalse(accounts.chatgpt_ready(self.cfg))
        self.assertTrue(accounts.chatgpt_ready(self.cfg))

    def test_removing_one_signs_that_one_out_and_leaves_the_first_alone(self):
        self.signed.add("")
        work = accounts.add(self.cfg, "codex", "Work")["id"]
        home = str(profiles.folder("codex", work))
        self.signed.add(home)
        accounts.remove(self.cfg, "codex", work)
        self.assertEqual([home_ for argv, home_ in self.ran if argv[-1] == "logout"], [home])
        self.assertEqual(self.signed, {""})
        with self.assertRaises(ValueError):
            accounts.remove(self.cfg, "codex", "")
        self.assertEqual(self.signed, {""})


class TestKeys(ProfileCase):
    def setUp(self):
        super().setUp()
        self.cfg = types.SimpleNamespace(agents={}, state_dir=self.dir)
        self.used = []

        def open_(cfg, ident, path, body=None, timeout=30.0):
            self.used.append(providers._key(ident))
            if "wrong" in self.used[-1]:
                raise providers.ProviderError("no", status=401)
            import io
            return io.BytesIO(json.dumps({"data": [{"id": "grok-9"}]}).encode())
        patch = mock.patch.object(providers, "_open", open_)
        patch.start()
        self.addCleanup(patch.stop)
        providers._models.clear()
        self.addCleanup(providers._models.clear)
        secrets.store("ai-xai", "first-key-000")
        self.addCleanup(secrets.delete, "ai-xai")

    def test_each_account_has_its_own_key_and_a_refused_one_is_not_added(self):
        with self.assertRaises(ValueError):
            accounts.add(self.cfg, "xai", "Work", "wrong-key-000")
        self.assertEqual(len(profiles.listing("xai")), 1)
        work = accounts.add(self.cfg, "xai", "Work", "second-key-000")["id"]
        self.assertEqual(providers._key("xai"), "first-key-000")
        profiles.use("xai", work)
        self.assertEqual(providers._key("xai"), "second-key-000")
        self.assertNotIn("second-key-000", (self.dir / "ai-accounts.json").read_text())
        accounts.remove(self.cfg, "xai", work)
        self.assertEqual((providers._key("xai"), secrets.get("ai-xai--" + work)), ("first-key-000", None))

    def test_the_first_account_comes_first(self):
        with self.assertRaisesRegex(ValueError, "Connect the first"):
            accounts.add(self.cfg, "mistral", "Work", "some-key-000")


class TestChats(CarryCase):
    """A chat keeps the accounts it began with, and an account at its limit is waited for: never replaced by another one."""

    def setUp(self):
        super().setUp()
        profiles.activate(self.cfg.state_dir)
        self.envs = []

    def agent(self, *scripts):
        agent = super().agent(*scripts)
        start = agent.popen

        def popen(argv, **kw):
            self.envs.append((kw.get("env") or {}).get("CLAUDE_CONFIG_DIR", ""))
            return start(argv, **kw)
        agent.popen = popen
        return agent

    def ask(self, agent, text, chat=None):
        before = agent.poll(0)["next"]
        info = agent.say(text, chat)
        return info["chat"], self.finish(agent, before, ident=info["id"])[-1]

    def test_a_chat_keeps_its_account_when_another_one_is_chosen_for_new_chats(self):
        agent = self.agent([[("text", "One.")], [("text", "Three.")]], [[("text", "Two.")]])
        first, _ = self.ask(agent, "tell me about rivers")
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        second, _ = self.ask(agent, "tell me about lakes")
        self.ask(agent, "tell me more about rivers", first)
        self.assertEqual(self.envs, ["", str(profiles.folder("claude", work))], "the first chat went on where it was")
        self.assertEqual(agent.accounts_of(first)["claude"], "")
        self.assertEqual(Chats(self.cfg).get(second)["accounts"], ["claude:" + work])

    def test_at_a_limit_the_other_account_is_neither_used_nor_offered(self):
        work = profiles.add("claude", "Work")["id"]
        agent, info = self.out([[("text", "From work.")]])
        self.assertEqual(self.envs, [""])
        self.assertEqual(agent.waiting_choices(info["chat"]), [], "another account of the same AI is not another AI")
        agent.resume_check(now=True)
        self.assertEqual(len(self.envs), 1)
        with self.assertRaisesRegex(ValueError, "limit"):
            agent.move_chat(info["chat"], "claude", work)
        self.assertEqual(agent.accounts_of(info["chat"])["claude"], "")
        # Its limit is its own: a chat its owner begins with the other account is answered.
        profiles.use("claude", work)
        chat, done = self.ask(agent, "tell me about lakes")
        self.assertEqual((done["status"], self.envs[-1]), ("done", str(profiles.folder("claude", work))))
        self.assertIn("claude", agent.resting(info["chat"]))
        self.assertNotIn("claude", agent.resting(chat))

    def test_what_waits_is_carried_on_with_the_account_it_was_asked_with_after_a_restart(self):
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        agent, info = self.out()
        profiles.use("claude", "")
        again = self.restart(agent, [[("text", "The plan.")]])
        self.assertTrue(any(name.startswith("claude@" + work) for name in again.cool), "its limit is remembered as its own")
        self.back(again)
        self.assertEqual(again.resume_check(), 1)
        self.settled(again)
        self.assertEqual(self.envs, [str(profiles.folder("claude", work))] * 2)

    def test_moving_a_chat_is_said_in_the_chat_and_starts_afresh_there(self):
        agent = self.agent([[("text", "One.")]], [[("text", "Two.")]])
        chat, _ = self.ask(agent, "tell me about rivers")
        work = profiles.add("claude", "Work")["id"]
        agent.move_chat(chat, "claude", work)
        self.assertEqual(self.rows(chat)[-1][1], "From here on, this chat uses your Claude account “Work”.")
        self.ask(agent, "and lakes", chat)
        self.assertEqual(self.envs, ["", str(profiles.folder("claude", work))])
        with self.assertRaises(ValueError):
            agent.move_chat(chat, "claude", "00000000")

    def test_a_removed_account_is_never_replaced_silently(self):
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        agent = self.agent([[("text", "One.")]], [[("text", "Two.")]])
        chat, _ = self.ask(agent, "tell me about rivers")
        profiles.remove("claude", work)
        agent._drop(chat)
        _, done = self.ask(agent, "and lakes", chat)
        self.assertEqual((len(self.envs), done["status"]), (1, "failed"))
        self.assertIn("Work", done["text"])
        agent.move_chat(chat, "claude", "")
        self.assertEqual(self.rows(chat)[-1][1], "From here on, this chat uses your Claude account “Main account”.")
        self.assertEqual(self.ask(agent, "and lakes", chat)[1]["status"], "done")

    def test_a_session_that_is_still_open_does_not_go_on_with_a_removed_account(self):
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        agent = self.agent([[("text", "One.")], [("text", "Two.")]])
        chat, _ = self.ask(agent, "tell me about rivers")
        profiles.remove("claude", work)                        # (its session is open and could answer)
        _, done = self.ask(agent, "and lakes", chat)
        self.assertEqual(done["status"], "failed")
        self.assertIn("Work", done["text"])

    def test_with_no_other_ai_the_reply_names_the_removed_account_and_not_a_missing_ai(self):
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        agent = self.agent([[("text", "One.")]])
        chat, _ = self.ask(agent, "tell me about rivers")
        profiles.remove("claude", work)
        with mock.patch.object(agent, "_no_ai", lambda *a, **k: True):
            with profiles.within(agent.accounts_of(chat)):
                words, waits = agent._all_out(mock.Mock(spoken=False), {})
        self.assertIn("“Work”, which was removed", words)
        self.assertFalse(waits)

    def test_removing_an_account_closes_its_sessions_and_waits_for_an_answer_that_is_being_given(self):
        work = profiles.add("claude", "Work")["id"]
        agent = self.agent([[("text", "One.")]], [[("text", "Two.")]])
        home, _ = self.ask(agent, "tell me about rivers")
        profiles.use("claude", work)
        chat, _ = self.ask(agent, "tell me about lakes")
        session = agent.sessions[chat]
        agent.turns[chat] = object()
        with self.assertRaises(ValueError):
            agent.leave_account(work)
        self.assertTrue(session.alive())
        del agent.turns[chat]
        agent.leave_account(work)
        self.assertEqual((list(agent.sessions), session.alive()), ([home], False))

    def test_chatgpt_uses_the_account_of_the_chat(self):
        work = profiles.add("codex", "Work")["id"]
        with profiles.within({"codex": work}):
            session = codex_brain.CodexSession(self.cfg, "default", "Be JARVIS.", "s1", 1, "k", False, exe="codex", popen=lambda *a, **k: None)
        self.assertEqual(session.env["CODEX_HOME"], str(profiles.folder("codex", work)))
        self.assertEqual(assistant.Assistant._scopes(("api", "chatgpt", "x")), ("api:chatgpt", "api:chatgpt:x"))


class TestJobs(EngineTestCase):
    def test_a_job_keeps_the_accounts_it_was_asked_with_also_when_it_had_to_wait(self):
        profiles.activate(self.state)
        work = profiles.add("claude", "Work")["id"]
        started = []
        engine = self.make_engine(spawner=lambda argv, cwd, env: started.append((Path(argv[-1]), env)) or 1)
        with mock.patch("jcc.jobs.agents.plan", return_value=types.SimpleNamespace(level="medium", agents=[], skipped={"claude": "resting"})), profiles.within({"claude": work}):
            self.assertEqual(engine.jobs.launch("20261224-120000-abcd", "job", "Make a page", project="none").status, "queued")
        with mock.patch("jcc.agents.available", return_value=True):
            engine.retry_queued()
        (folder, env), = started
        self.assertEqual(json.loads((folder / "job.json").read_text("utf-8"))["accounts"], {"claude": work})
        self.assertNotIn("CLAUDE_CONFIG_DIR", env, "the job sets it for itself")

    def test_a_job_process_uses_its_own_accounts_whatever_new_chats_use(self):
        profiles.activate(self.state)
        work = profiles.add("claude", "Work")["id"]
        profiles.use("claude", work)
        self.addCleanup(profiles.only, None)
        profiles.only({})
        self.assertEqual(profiles.environ(), {})
        profiles.only({"claude": work})
        profiles.use("claude", "")
        self.assertEqual(profiles.environ(), {"CLAUDE_CONFIG_DIR": str(profiles.folder("claude", work))})


if __name__ == "__main__":
    unittest.main()
