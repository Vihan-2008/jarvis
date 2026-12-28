"""The Projects workspace: modes give each seat its model, the manager approves before anything runs, agents run in parallel."""
import json
import threading
import time
import types
import unittest
from unittest import mock

from jcc import config, hq, hq_modes
from tests.helpers import EngineTestCase

CATALOG = [
    {"id": "claude:haiku", "provider": "claude", "model": "haiku", "label": "Haiku 5.5", "efforts": []},
    {"id": "claude:sonnet", "provider": "claude", "model": "sonnet", "label": "Sonnet 5.5", "efforts": ["low", "medium", "high", "xhigh", "max"]},
    {"id": "claude:opus", "provider": "claude", "model": "opus", "label": "Opus 5.5", "efforts": ["low", "medium", "high", "xhigh", "max"]},
    {"id": "claude:claude-opus-4-8", "provider": "claude", "model": "claude-opus-4-8", "label": "Opus 4.8", "efforts": ["low", "medium", "high"]},
    {"id": "codex:gpt-6.2-sol", "provider": "codex", "model": "gpt-6.2-sol", "label": "GPT-6.2-Sol", "efforts": ["low", "medium", "high", "xhigh", "max"]},
    {"id": "codex:gpt-6.1-sol", "provider": "codex", "model": "gpt-6.1-sol", "label": "GPT-6.1-Sol", "efforts": ["low", "medium", "high", "xhigh", "max"]},
    {"id": "codex:gpt-6.2-astra", "provider": "codex", "model": "gpt-6.2-astra", "label": "GPT-6.2-Astra", "efforts": ["low", "medium", "high", "xhigh", "max"]},
    {"id": "codex:gpt-6-luna", "provider": "codex", "model": "gpt-6-luna", "label": "GPT-6-Luna", "efforts": ["low", "medium", "high", "xhigh", "max"]},
    {"id": "codex:gpt-5.6-luna", "provider": "codex", "model": "gpt-5.6-luna", "label": "GPT-5.6-Luna", "efforts": ["low", "medium", "high", "xhigh", "max"]},
]


class ModesTest(unittest.TestCase):
    def test_claude_keeps_no_copy_of_a_turn(self):
        for tools in (hq.AGENT_TOOLS, hq.LOOK_TOOLS, "Read"):
            self.assertIn("--no-session-persistence", hq.claude_argv("claude", "You plan.", "sonnet", "", tools))

    def seats(self, mode, here=("claude", "codex"), **kw):
        return hq_modes.resolve(None, mode, catalog=CATALOG, here=list(here), **kw)

    def test_presets_as_asked(self):
        simple = self.seats("simple")["seats"]
        self.assertEqual([simple[s]["model"] for s in hq_modes.SEATS], ["sonnet", "haiku", "haiku", "haiku", "sonnet"])
        complex_ = self.seats("complex")["seats"]
        self.assertEqual([complex_[s]["model"] for s in hq_modes.SEATS], ["opus", "sonnet", "haiku", "sonnet", "opus"])
        advanced = self.seats("advanced")["seats"]
        self.assertEqual([advanced[s]["model"] for s in hq_modes.SEATS], ["opus", "opus", "sonnet", "opus", "opus"])
        self.assertEqual(advanced["hard"]["effort"], "xhigh")
        self.assertEqual(simple["easy"]["effort"], "")          # Haiku takes no effort level at all

    def test_chatgpt_only_maps_to_newest_gpt_family(self):
        got = self.seats("complex", here=["codex"])
        self.assertEqual(got["provider"], "codex")
        self.assertTrue(got["fallback"])
        self.assertEqual([got["seats"][s]["model"] for s in hq_modes.SEATS], ["gpt-6.2-astra", "gpt-6.2-sol", "gpt-6-luna", "gpt-6.2-sol", "gpt-6.2-astra"])
        self.assertEqual(got["seats"]["easy"]["effort"], "low")

    def test_nothing_connected_says_so(self):
        with self.assertRaises(ValueError):
            self.seats("simple", here=[])
        with self.assertRaises(ValueError):
            self.seats("simple", here=["codex"], provider="claude")

    def test_custom_and_clamping(self):
        custom = {s: {"model": "claude:claude-opus-4-8", "effort": "max"} for s in hq_modes.SEATS}
        custom["easy"] = {"model": "codex:gpt-6-luna", "effort": "low"}
        got = self.seats("custom", custom=custom)
        self.assertEqual(got["seats"]["manager"]["effort"], "high")       # Opus 4.8 goes no higher
        self.assertEqual(got["provider"], "mixed")
        with self.assertRaises(ValueError):
            self.seats("custom", custom=custom, here=["claude"])          # a GPT seat with no ChatGPT here


def answer(value):
    return {"text": json.dumps(value), "usage": {"input": 100, "output": 20, "cached": 0, "cost": 0.01}}


PLAN = {"summary": "Three parts.", "tasks": [{"n": 1, "title": "Find the bug", "detail": "Look in calc.py.", "difficulty": "easy", "kind": "answer"},
                                            {"n": 2, "title": "Fix the bug", "detail": "In calc.py.", "difficulty": "hard", "kind": "build"},
                                            {"n": 3, "title": "Write notes", "detail": "A short summary.", "difficulty": "medium", "kind": "answer",
                                             "model": "opus"}], "questions": []}


class Hands:
    def __init__(self, turns, slow=0.0):
        self.turns, self.asked, self.built, self.slow = list(turns), [], [], slow
        self.lock, self.together, self.most = threading.Lock(), 0, 0

    def think(self, system, prompt, seat, cwd, agent=False):
        if agent:
            with self.lock:
                self.together += 1
                self.most = max(self.most, self.together)
            time.sleep(self.slow)
            with self.lock:
                self.together -= 1
                self.asked.append(("agent", seat["model"], prompt))
            return {"text": "Found it on line 4.", "usage": {}}
        with self.lock:
            self.asked.append(("lead" if "lead" in system[:40] else "manager", seat["model"], prompt))
            return answer(self.turns.pop(0))

    def build(self, project, thread, task, brief):
        self.built.append((task["seat"]["model"], task["seat"]["effort"], brief))
        return "job-1"

    def report(self, job):
        return {"status": "done", "text": "Result: merged. Checks: all passed."}


class RunTest(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (self.tmp / "calc").mkdir()
        self.cfg.projects["calc"] = types.SimpleNamespace(key="calc", name="Calculator", path=self.tmp / "calc")
        self._pause, hq.PAUSE = hq.PAUSE, 0.0
        self._resolve = hq_modes.resolve
        hq_modes.resolve = lambda cfg, mode, custom=None, provider="auto", **kw: self._resolve(cfg, mode, custom, provider, catalog=CATALOG, here=["claude"])

    def tearDown(self):
        hq.PAUSE, hq_modes.resolve = self._pause, self._resolve
        super().tearDown()

    def go(self, turns, mode="complex", folder="calc", slow=0.0):
        hands = Hands(turns, slow)
        project = hq.create(self.cfg, "Calculator fixes", mode, folder)
        thread = hq.new_thread(self.cfg, project["id"], "The subtract button gives the wrong answer. Fix it.")
        hq.start(self.cfg, project["id"], thread["id"], hands, wait=True)
        return hands, project["id"], hq._thread(hq._read(self.cfg, project["id"]), thread["id"])

    def test_whole_run_manager_approves_twice(self):
        hands, pid, thread = self.go([PLAN, {"verdict": "approve", "notes": "Good plan.", "changes": []}, {"result": "Fixed: subtract had its operands swapped."},
                                      {"verdict": "accept", "to_owner": "The bug is fixed and tested."}])
        run = thread["runs"][-1]
        self.assertEqual(run["status"], "done")
        self.assertEqual([a[0] for a in hands.asked if a[0] != "agent"], ["lead", "manager", "lead", "manager"])
        self.assertEqual(hands.asked[0][1], "sonnet")                    # Complex: Sonnet leads,
        self.assertEqual(hands.asked[1][1], "opus")                      # Opus manages
        seats = {k["n"]: k["seat"]["model"] for k in run["plan"]["tasks"]}
        self.assertEqual(seats, {1: "haiku", 2: "opus", 3: "sonnet"})    # the model the lead named for task 3 is not taken
        self.assertEqual(hands.built[0][:2], ("opus", "high"))
        self.assertEqual([m["role"] for m in thread["messages"]][-2:], ["lead", "manager"])
        self.assertIn("listing", dir(hq))
        self.assertEqual(hq.listing(self.cfg)[0]["threads"][0]["status"], "done")

    def test_nothing_runs_before_approval_and_owner_question(self):
        hands, pid, thread = self.go([PLAN, {"verdict": "ask_owner", "question": "May it change the public API?"}])
        run = thread["runs"][-1]
        self.assertEqual(run["status"], "waiting_owner")
        self.assertFalse(hands.built)
        self.assertFalse([a for a in hands.asked if a[0] == "agent"])
        self.assertEqual(hq.listing(self.cfg)[0]["waiting"][0]["ask"], "May it change the public API?")
        hands.turns = [{"verdict": "approve", "changes": [{"n": 2, "drop": True}]}, {"result": "Found and noted."}, {"verdict": "accept"}]
        hq.tell(self.cfg, pid, thread["id"], "No, keep the API as it is.")
        hq.start(self.cfg, pid, thread["id"], hands, wait=True)
        run = hq._thread(hq._read(self.cfg, pid), thread["id"])["runs"][-1]
        self.assertEqual(run["status"], "done")
        self.assertFalse(hands.built)                                     # task 2 was dropped by the manager
        managers = [a for a in hands.asked if a[0] == "manager"]
        self.assertIn("keep the API", managers[1][2])                     # the manager read the owner's answer

    def test_redo_then_accept_and_parallel_cap(self):
        many = {"summary": "Many.", "tasks": [{"n": n, "title": f"Look {n}", "detail": "", "difficulty": "easy", "kind": "answer"} for n in range(1, 7)]}
        hands, pid, thread = self.go([many, {"verdict": "approve"}, {"result": "Looked."}, {"verdict": "redo", "redo": [2], "notes": "Too vague."},
                                      {"result": "Looked again."}, {"verdict": "accept"}], slow=0.05)
        run = thread["runs"][-1]
        self.assertEqual(run["status"], "done")
        self.assertEqual(run["redos"], 1)
        self.assertLessEqual(hands.most, hq.AT_ONCE)
        self.assertGreater(hands.most, 1)                                 # they really ran side by side
        self.assertIn("Too vague", [a for a in hands.asked if a[0] == "agent"][-1][2])

    def test_no_folder_means_no_building_and_bad_answers_halt(self):
        hands, pid, thread = self.go([PLAN, {"verdict": "approve"}, {"result": "Done."}, {"verdict": "accept"}], folder="")
        self.assertFalse(hands.built)
        self.assertTrue(all(k["kind"] == "answer" for k in thread["runs"][-1]["plan"]["tasks"]))
        hands, pid, thread = self.go(["not json", "still not json"])
        self.assertEqual(thread["runs"][-1]["status"], "halted")

    def test_stop_and_simple_mode(self):
        hands, pid, thread = self.go([PLAN, {"verdict": "approve"}, {"result": "Done."}, {"verdict": "accept"}], mode="simple")
        self.assertEqual(hands.asked[0][1], "haiku")
        self.assertEqual(hands.asked[1][1], "sonnet")
        self.assertEqual({k["n"]: k["seat"]["model"] for k in thread["runs"][-1]["plan"]["tasks"]}, {1: "haiku", 2: "sonnet", 3: "haiku"})
        hq.tell(self.cfg, pid, thread["id"], "Now add a multiply button.")
        stopped = hq.stop(self.cfg, pid, thread["id"])
        self.assertEqual(stopped["runs"][-1]["status"], "stopped")
        with self.assertRaises(hq.HQError):
            hq.start(self.cfg, pid, thread["id"], hands)

    def test_one_easy_task_skips_the_plan_check_not_the_result_check(self):
        one = {"summary": "One look.", "tasks": [{"n": 1, "title": "Read the readme", "detail": "", "difficulty": "easy", "kind": "answer"}], "questions": []}
        hands, pid, thread = self.go([one, {"result": "It says hello."}, {"verdict": "accept"}])
        run = thread["runs"][-1]
        self.assertEqual(run["status"], "done")
        self.assertEqual([a[0] for a in hands.asked if a[0] != "agent"], ["lead", "lead", "manager"])
        self.assertTrue(run["reviews"][0]["automatic"])

    def test_known_folders_are_projects_once_and_removed_stay_removed(self):
        rows = hq.listing(self.cfg)
        self.assertEqual([(r["name"], r["folder"], r["mode"], r["threads"]) for r in rows], [("Calculator", "calc", hq.ADOPT_MODE, [])])
        self.assertEqual(len(hq.listing(self.cfg)), 1)                    # read again: not taken in twice
        hq.remove(self.cfg, rows[0]["id"])
        self.assertEqual(hq.listing(self.cfg), [])                        # removed from Projects stays removed
        (self.tmp / "web").mkdir()
        self.cfg.projects["web"] = types.SimpleNamespace(key="web", name="Website", path=self.tmp / "web")
        self.assertEqual([r["name"] for r in hq.listing(self.cfg)], ["Website"])   # a folder added in Code later appears

    def test_a_new_project_can_have_a_new_folder(self):
        made = []
        from jcc import workspace
        real = workspace.create

        def fake(cfg, name, kind="any"):
            made.append((name, kind))
            cfg.projects["bakery-site"] = types.SimpleNamespace(key="bakery-site", name=name, path=self.tmp / "bakery-site")
            return {"key": "bakery-site", "name": name}
        workspace.create = fake
        try:
            project = hq.create(self.cfg, "Bakery site", "simple", hq.NEW_FOLDER)
            self.assertEqual((project["folder"], project["mode"], made), ("bakery-site", "simple", [("Bakery site", "any")]))
            self.assertEqual(sum(r["folder"] == "bakery-site" for r in hq.listing(self.cfg)), 1)
            with self.assertRaises(hq.HQError):                           # a team that cannot be made makes no folder
                hq.create(self.cfg, "Other", "nonsense", hq.NEW_FOLDER)
            self.assertEqual(len(made), 1)
        finally:
            workspace.create = real

    def test_projects_work_at_the_same_time(self):
        one = {"summary": "One part.", "tasks": [{"n": 1, "title": "Answer", "detail": "Say it.", "difficulty": "easy", "kind": "answer"}], "questions": []}
        shared = Hands([])
        both = [Hands([one, {"result": "Done."}, {"verdict": "accept"}], slow=0.4) for _ in range(2)]
        def counted(h):
            inner = h.think
            def think(system, prompt, seat, cwd, agent=False):
                if agent:
                    with shared.lock:
                        shared.together += 1
                        shared.most = max(shared.most, shared.together)
                    until = time.time() + 4                               # a busy computer can be slow to start the other one
                    while shared.most < 2 and time.time() < until:
                        time.sleep(0.01)
                try:
                    return inner(system, prompt, seat, cwd, agent)
                finally:
                    if agent:
                        with shared.lock:
                            shared.together -= 1
            h.think = think
        ids = []
        for n, h in enumerate(both):
            counted(h)
            p = hq.create(self.cfg, f"Project {n}", "simple")
            t = hq.new_thread(self.cfg, p["id"], "Say what a list comprehension is.")
            hq.start(self.cfg, p["id"], t["id"], h)
            ids.append((p["id"], t["id"]))
        deadline = time.time() + 10
        while time.time() < deadline and any(hq._thread(hq._read(self.cfg, p), t)["runs"][-1]["status"] != "done" for p, t in ids):
            time.sleep(0.05)
        self.assertEqual([hq._thread(hq._read(self.cfg, p), t)["runs"][-1]["status"] for p, t in ids], ["done", "done"])
        self.assertEqual(shared.most, 2)                                  # both projects' agents were at work together

    def claude_turn(self, folder, agent=True):
        """The command line of one Claude turn in a project's folder. Nothing is started."""
        started = []

        def process(argv, **kw):
            started.append(argv)
            return types.SimpleNamespace(stdout=json.dumps({"result": "Read it."}), stderr="")
        project = hq.create(self.cfg, "Reading", "simple", folder)
        with mock.patch("jcc.agents.resolve_command", return_value="claude"):
            hq.thinker(self.cfg, process)(hq.AGENT, "Look.", {"provider": "claude", "model": "haiku"}, hq._cwd(self.cfg, project), agent=agent)
        return started[0]

    def test_an_agent_in_a_real_folder_searches_the_web_but_opens_no_page(self):
        argv = self.claude_turn("calc")
        self.assertEqual(argv[argv.index("--tools") + 1], "Read,Glob,Grep,WebSearch")
        self.assertEqual(argv[argv.index("--allowedTools") + 1], "WebSearch")
        argv = self.claude_turn("")                                       # an empty room of its own: no files, so pages may be opened
        self.assertIn("WebFetch", argv[argv.index("--tools") + 1])

    def test_no_turn_reads_keys_and_secret_files(self):
        for agent in (True, False):
            argv = self.claude_turn("calc", agent)
            self.assertIn("--disallowedTools", argv)
            denied = argv[argv.index("--disallowedTools") + 1:]
            for rule in ("Read(**/.env)", "Read(**/.env.*)", "Read(**/*.pem)", "Read(**/*.key)", "Read(**/id_rsa)", "Read(**/credentials.json)", "Read(~/.ssh/**)"):
                self.assertIn(rule, denied)

    def test_ids_are_checked(self):
        with self.assertRaises(hq.HQError):
            hq.get(self.cfg, "../../secrets")
        with self.assertRaises(hq.HQError):
            hq.create(self.cfg, "X", "simple", folder="not-a-project")


if __name__ == "__main__":
    unittest.main()
