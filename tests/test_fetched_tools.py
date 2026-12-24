"""What JARVIS fetches by itself: the download (jcc/fetching.py), the tools for building software (jcc/toolbox.py) and the
AI that runs on this computer (jcc/ownai.py). Nothing here reaches the internet or starts a real AI."""
import hashlib
import io
import os
import sys
import threading
import time
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from tests.helpers import EngineTestCase

from jcc import app_help, assistant, config, decide, fetching, ownai, providers, standin, toolbox, voice_tools

DATA = bytes(range(256)) * 4000
SHA = hashlib.sha256(DATA).hexdigest()


class Answer(io.BytesIO):
    def __init__(self, body, status=200, breaks=None):
        super().__init__(body)
        self.status, self.left = status, breaks

    def read(self, size=-1):
        if self.left is not None:
            if self.left <= 0:
                raise ConnectionResetError("broken off")
            size = min(size, self.left)
            self.left -= size
        return super().read(size)


class Site:
    """A web server that breaks off after so many bytes, each time it is asked."""
    def __init__(self, body=DATA, breaks=(), ranges=True):
        self.body, self.breaks, self.ranges, self.asked = body, list(breaks), ranges, []

    def __call__(self, request, timeout=0):
        wanted = request.get_header("Range")
        self.asked.append(wanted)
        at = int(wanted[6:-1]) if wanted and self.ranges else 0
        return Answer(self.body[at:], 206 if at else 200, self.breaks.pop(0) if self.breaks else None)


class Fetching(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.to = Path(config.load().state_dir) / "f" / "file.bin"

    def get(self, site, **more):
        return fetching.get("https://example.test/file.bin", len(DATA), SHA, self.to, open_=site, wait=lambda s: None, **more)

    def test_a_broken_download_carries_on_where_it_stopped(self):
        site = Site(breaks=[300_000, 0, 200_000])
        self.assertEqual(self.get(site).read_bytes(), DATA)
        self.assertEqual(site.asked[0], None)
        self.assertEqual(site.asked[-1], "bytes=500000-")
        self.assertEqual([p.name for p in self.to.parent.iterdir()], ["file.bin"])

    def test_a_server_that_starts_again_is_not_added_to_what_is_here(self):
        self.assertEqual(self.get(Site(breaks=[300_000], ranges=False)).read_bytes(), DATA)

    def test_another_file_is_not_kept(self):
        for body in (DATA[:-1] + b"x", DATA + b"more"):
            with self.assertRaisesRegex(fetching.NotFetched, "not the file it should be"):
                self.get(Site(body))
            self.assertEqual(list(self.to.parent.iterdir()), [])

    def test_no_internet_is_said_soon_and_what_arrived_is_kept(self):
        offline = Site(breaks=[0] * 20)
        with self.assertRaisesRegex(fetching.NotFetched, "internet"):
            self.get(offline)
        self.assertEqual(len(offline.asked), fetching.OFFLINE)
        with self.assertRaises(fetching.NotFetched):
            self.get(Site(breaks=[300_000] + [0] * 20))
        self.assertEqual(self.to.with_name("file.bin.part").stat().st_size, 300_000)

    def test_stopping_keeps_what_arrived_and_a_full_disk_is_said_first(self):
        have = []
        with self.assertRaises(fetching.Stopped):
            self.get(Site(), step=have.append, stop=lambda: len(have) > 1)
        self.assertGreater(self.to.with_name("file.bin.part").stat().st_size, 0)
        site = Site()
        with mock.patch.object(fetching.shutil, "disk_usage", return_value=types.SimpleNamespace(free=5_000)), self.assertRaisesRegex(fetching.NotFetched, "not enough room"):
            self.get(site)
        self.assertEqual(site.asked, [])

    def test_the_tests_themselves_fetch_nothing(self):
        with self.assertRaisesRegex(fetching.NotFetched, "in a test"):
            fetching.get("https://example.test/x", 1, SHA, self.to)


class Toolbox(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.kept = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(self.kept)))
        for patch in (mock.patch.object(toolbox, "_own", {}), mock.patch.object(toolbox, "machine", return_value="windows"),
                      mock.patch.object(toolbox, "own", return_value=False)):
            patch.start()
            self.addCleanup(patch.stop)

    def give(self, tool):
        """A download that brings an archive with the tool's program in its place."""
        name, place = (tool + ".exe" if os.name == "nt" else tool), toolbox.FILES[tool]["windows"][4]

        def get(url, size, digest, to, *_):
            self.assertTrue(url.startswith("https://") and len(digest) == 64 and size > 1_000_000)
            with zipfile.ZipFile(to, "w") as pack:
                pack.writestr(f"{place}/{name}", "program")
            return to
        return get

    def test_a_tool_comes_once_and_is_found_by_what_jarvis_starts(self):
        get = mock.Mock(side_effect=self.give("git"))
        toolbox.need("git", get)
        toolbox.need("git", get)
        self.assertEqual(get.call_count, 1)
        self.assertTrue(toolbox.fetched("git"))
        self.assertEqual(os.environ["PATH"].split(os.pathsep)[0], str(toolbox._place("git")))
        self.assertIn(str(Path(sys.executable).parent), os.environ["PATH"].split(os.pathsep))
        self.assertEqual(os.environ["PIP_REQUIRE_VIRTUALENV"], "1")

    def test_the_computers_own_is_used_when_it_works(self):
        get = mock.Mock()
        with mock.patch.object(toolbox, "own", return_value=True):
            before = os.environ["PATH"]
            toolbox.need("git", get)
            toolbox.use()
        get.assert_not_called()
        self.assertEqual(os.environ["PATH"], before)

    def test_why_it_could_not_come_is_said_in_words(self):
        with self.assertRaisesRegex(toolbox.ToolMissing, "This needs Git, and JARVIS could not fetch it. No room."):
            toolbox.need("git", mock.Mock(side_effect=fetching.NotFetched("No room.")))
        self.assertEqual([p for p in (toolbox.folder() / "git").iterdir()], [])
        with mock.patch.object(toolbox, "machine", return_value=""), self.assertRaisesRegex(toolbox.ToolMissing, "git-scm.com"):
            toolbox.need("git")

    def test_node_comes_only_for_work_that_uses_it(self):
        said = []
        with mock.patch.object(toolbox, "need") as need:
            toolbox.for_project(self.tmp, "Tidy the notes", said.append)
            need.assert_not_called()
            toolbox.for_project(self.tmp, "Build a React page", said.append)
            (Path(self.tmp) / "package.json").write_text("{}", "utf-8")
            toolbox.for_project(self.tmp, "Tidy the notes")
        self.assertEqual([c.args for c in need.call_args_list], [("node",), ("node",)])
        self.assertEqual(said, ["Getting Node.js for this work"])
        toolbox.for_project(self.tmp)                              # (offline: the work goes on, its checks say what is missing)

    def test_every_part_of_the_scanner_is_pinned(self):
        lines = [l for l in toolbox.LOCK.read_text("utf-8").splitlines() if l and not l.startswith((" ", "#"))]
        self.assertGreater(len(lines), 50)
        self.assertTrue(all("==" in l for l in lines))
        self.assertGreaterEqual(toolbox.LOCK.read_text("utf-8").count("--hash=sha256:"), len(lines))


@unittest.skipUnless(sys.platform in ("win32", "darwin"), "windows and mac stand-ins")
class StandIns(EngineTestCase):
    def test_a_program_that_only_offers_to_install_itself_is_not_there(self):
        place = r"C:\Users\x\AppData\Local\Microsoft\WindowsApps\python.exe" if os.name == "nt" else "/usr/bin/git"
        for code, there in ((1, False), (0, True)):
            with mock.patch.object(toolbox.shutil, "which", return_value=place), mock.patch.object(toolbox.subprocess, "run", return_value=types.SimpleNamespace(returncode=code)):
                self.assertIs(toolbox._works("git"), there)


class OwnAI(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()
        for patch in (mock.patch.object(ownai, "_job", {}), mock.patch.object(ownai, "_run", {}), mock.patch.object(ownai.ownvoice, "machine", return_value="windows"),
                      mock.patch.object(ownai.ownvoice, "_memory", return_value=16_000_000_000), mock.patch.object(ownai, "_graphics", return_value=0),
                      mock.patch.object(ownai, "CALM", 0)):
            patch.start()
            self.addCleanup(patch.stop)

    def bring(self, url, size, digest, to, step=lambda have: None, stop=lambda: False):
        if to.suffix == ".zip":
            with zipfile.ZipFile(to, "w") as pack:
                pack.writestr("build/llama-server.exe", "program")
                pack.writestr("build/part.dll", "part")
        else:
            with to.open("wb") as out:
                out.truncate(size)
        step(size)
        return to

    def small(self):
        patch = mock.patch.dict(ownai.MODELS, {name: (row[0], row[1], 5000 + n, *row[3:]) for n, (name, row) in enumerate(ownai.MODELS.items())})
        patch.start()
        self.addCleanup(patch.stop)

    def wait(self):
        ownai._job["thread"].join(10)
        return ownai.status(self.cfg)

    @unittest.skipUnless(os.name == "nt", "the Windows program's name")
    def test_it_comes_is_ready_and_is_removed(self):
        self.small()
        self.assertFalse(providers.connected(self.cfg, "own"))
        ownai.fetch(self.cfg, self.bring)
        now = self.wait()
        self.assertTrue(now["ready"] and now["came"] and not now["fetching"] and not now["error"])
        self.assertTrue(providers.connected(self.cfg, "own"))
        self.assertEqual(sorted(p.name for p in ownai.folder(self.cfg).iterdir()), sorted([ownai._program(self.cfg).parent.name, ownai._weights(self.cfg).name]))
        self.assertIn("own", providers.ready(self.cfg))
        self.assertFalse(ownai.remove(self.cfg)["ready"])
        self.assertFalse(ownai.folder(self.cfg).exists())

    def test_the_suggestion_fits_the_computer(self):
        light, *_, best = ownai.MODELS
        for memory, card, machine, right in ((8e9, 8e9, "windows", light), (32e9, 0, "windows", light), (32e9, 0.5e9, "windows", light), (32e9, 8.5e9, "windows", best),
                                             (17e9, 0, "mac-arm", best), (8.5e9, 0, "mac-arm", light), (4e9, 8e9, "windows", ""), (32e9, 0, "mac-intel", "")):
            with mock.patch.object(ownai.ownvoice, "_memory", return_value=int(memory)), mock.patch.object(ownai, "_graphics", return_value=int(card)), \
                    mock.patch.object(ownai.ownvoice, "machine", return_value=machine):
                self.assertEqual(ownai.suggested(), right, (memory, card, machine))
                self.assertEqual([row["id"] for row in ownai.status(self.cfg)["models"] if row["best"]], [right] if right else [])
        self.assertEqual(set(ownai.ABOUT), set(ownai.MODELS), "each has its words")

    @unittest.skipUnless(os.name == "nt", "the Windows program's name")
    def test_another_model_takes_over_only_once_it_is_here(self):
        self.small()
        light, other, *_ = ownai.MODELS
        ownai.fetch(self.cfg, self.bring)
        self.assertEqual(self.wait()["model"], light)
        go = threading.Event()

        def slowly(url, size, digest, to, step, stop):
            self.assertTrue(go.wait(5))
            return self.bring(url, size, digest, to, step)
        ownai.fetch(self.cfg, slowly, other)
        now = ownai.status(self.cfg)
        self.assertTrue(now["ready"] and now["fetching"], "the first is still there to answer")
        self.assertEqual((now["model"], providers.models(self.cfg, "own")), (light, [light]))
        self.assertEqual({row["id"]: (row["ready"], row["fetching"]) for row in now["models"]}[other], (False, True))
        ownai._run.update(answers=1, proc=mock.Mock(poll=lambda: None))
        go.set()
        time.sleep(0.2)
        self.assertTrue(ownai._whole(self.cfg, light), "not while it is answering")
        proc = ownai._run["proc"]
        ownai._run["answers"] = 0
        self.assertEqual(self.wait()["model"], other)
        proc.kill.assert_called_once()
        self.assertFalse(ownai._weights(self.cfg, light).exists())
        self.assertEqual(providers.models(self.cfg, "own"), [other])

    def test_the_chosen_model_is_carried_on_with_after_a_restart(self):
        _, other, *_ = ownai.MODELS
        ownai.fetch(self.cfg, mock.Mock(side_effect=fetching.NotFetched("The download stopped.")), other)
        self.assertEqual(self.wait()["model"], other)
        ownai._job.clear()
        get = mock.Mock(side_effect=fetching.NotFetched("The download stopped."))
        with mock.patch.object(ownai.fetching, "get", get), mock.patch.object(ownai, "_program", return_value=ownai.folder(self.cfg) / "wanted"):
            ownai.fetch(self.cfg, get)
            self.wait()
        self.assertIn(ownai.MODELS[other][1], get.call_args[0][0])
        with self.assertRaises(ValueError):
            ownai.fetch(self.cfg, get, "another")

    @unittest.skipUnless(os.name == "nt", "the Windows program's name")
    def test_a_started_change_can_be_taken_back(self):
        self.small()
        light, other, *_ = ownai.MODELS
        ownai.fetch(self.cfg, self.bring)
        self.wait()
        ownai._part(self.cfg, other).write_bytes(b"x" * 100)
        self.assertEqual({row["id"]: row["done"] for row in ownai.status(self.cfg)["models"]}[other], 100)
        now = ownai.remove(self.cfg, other)
        self.assertTrue(now["ready"] and now["model"] == light and not now["came"])
        self.assertFalse(ownai._part(self.cfg, other).exists())

    def test_the_size_and_what_it_cannot_do_are_known_before_anything_comes(self):
        now = ownai.status(self.cfg)
        self.assertTrue(now["can"] and not now["ready"] and not now["fetching"])
        self.assertEqual(now["size_said"], "2.9 GB")
        for words in ("slow", "search the web", "pictures", "build software"):
            self.assertIn(words, now["cannot"])
        self.assertFalse(ownai.folder(self.cfg).exists())

    def test_a_computer_that_cannot_have_it_is_told_why(self):
        with mock.patch.object(ownai.ownvoice, "machine", return_value="mac-intel"):
            now = ownai.status(self.cfg)
            self.assertFalse(now["can"] or ownai.fetch(self.cfg, self.bring)["fetching"])
            self.assertIn("Intel", now["why_not"])
        with mock.patch.object(ownai.ownvoice, "_memory", return_value=4_000_000_000):
            self.assertIn("8 GB of memory", ownai.status(self.cfg)["why_not"])

    def test_a_failed_download_says_why_and_a_stopped_one_does_not(self):
        ownai.fetch(self.cfg, mock.Mock(side_effect=fetching.NotFetched("The download stopped.")))
        self.assertEqual(self.wait()["error"], "The download stopped.")
        self.assertTrue(ownai._wanted(self.cfg).exists())          # (no internet: tried again when JARVIS starts)
        started = threading.Event()

        def slow(url, size, digest, to, step, stop):
            started.set()
            while not stop():
                time.sleep(0.01)
            raise fetching.Stopped("It was stopped.")
        ownai.fetch(self.cfg, slow)
        started.wait(5)
        now = ownai.pause(self.cfg)
        self.assertFalse(now["fetching"] or now["error"])
        with mock.patch.object(ownai, "fetch") as again:
            ownai.resume(self.cfg)
            again.assert_not_called()                              # (stopped by the owner: it stays stopped)
        started.clear()
        ownai.fetch(self.cfg, slow)
        started.wait(5)
        ownai.pause(self.cfg, closing=True)
        with mock.patch.object(ownai, "fetch") as again:
            ownai.resume(self.cfg)
            again.assert_called_once()                             # (only JARVIS was closed: it carries on)

    def test_it_is_reached_by_this_computer_only(self):
        command = ownai._command(self.cfg, 5, False)
        self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")
        self.assertIn("--offline", command)
        self.assertNotIn("--api-key", command)                     # (a command line can be read by other programs)
        self.assertNotIn("own", decide.API_ORDER)                  # (small decisions never start it)

    def test_choosing_it_again_undoes_a_disconnect(self):
        providers._save(self.cfg, {"own": {"off": True}})
        with mock.patch.object(ownai, "fetch", return_value={}):
            providers.fetch_own(self.cfg)
        self.assertFalse((providers.settings(self.cfg).get("own") or {}).get("off"))

    def test_the_privacy_page_names_every_place(self):
        entry = next(e for e in app_help.DATA_MAP if e["key"] == "tools")
        for url in (ownai.ENGINE, ownai.HUB, toolbox.GIT_WIN, toolbox.GIT_MAC, toolbox.NODE):
            self.assertIn(url.split("/")[2], entry["hosts"])


class Connections(EngineTestCase):
    def test_every_service_can_be_listed_while_it_is_connected(self):
        with mock.patch.object(providers, "connected", return_value=True), mock.patch.object(providers, "models", return_value=["some-model"]):
            rows = [providers.describe(config.load(), ident) for ident in providers.CATALOG]
        self.assertIn("own", [row["id"] for row in rows])
        self.assertTrue(all(isinstance(row["picks"], list) for row in rows))

    def test_small_models_on_this_computer_must_choose_before_they_speak(self):
        def picks(ident, model):
            return standin.ApiSession(config.load(), ident, model, "s", "x").picks
        self.assertEqual([ident for ident in providers.CATALOG if picks(ident, "qwen2.5:7b")], ["own", "ollama", "lmstudio"])
        self.assertTrue(picks("ollama", "mistral:latest"), "a name that does not tell its size counts as small")
        self.assertFalse(picks("ollama", "gpt-oss:20b") or picks("lmstudio", "llama-3.3-70b"), "a larger one speaks freely")
        large = standin.ApiSession(config.load(), "ollama", "gpt-oss:20b", "s", "x")
        large.said = "write a thank-you note for Mira"
        self.assertFalse(large._unasked("remember", {"fact": "x"}) or large._unasked("send_email", {"to": "mira@example.com"}), "and nothing it asks for is dropped")
        options, helper = assistant.settings(config.load()), {"name": "JARVIS", "instructions": ""}
        self.assertIn("just_answer", assistant.standin_prompt(config.load(), options, helper, "ollama", model="qwen2.5:7b"))
        self.assertNotIn("just_answer", assistant.standin_prompt(config.load(), options, helper, "ollama", model="gpt-oss:20b"))


class Picks(unittest.TestCase):
    """The small model has to choose a tool, or to answer, before it may speak."""
    def ask(self, *turns, prompt="[typed] set a timer for ten minutes\n\n(Now: Monday. In front: Notes.)"):
        left, asked, did = list(turns), [], []

        def stream(cfg, provider, model, messages, tools=None, choice="", **more):
            asked.append((choice, [dict(m) for m in messages], [t["function"]["name"] for t in tools or []]))
            yield left.pop(0)
            yield {"done": "stop", "usage": {}}

        def call(name, given):
            did.append((name, given))
            return "Timer set for 10 minutes.", False
        helper = types.SimpleNamespace(tools=lambda: voice_tools.TOOLS, call=call, close=lambda: None)
        session = standin.ApiSession(None, "own", "gemma-4-e2b", "You are JARVIS.", "s1", helper=lambda: helper, stream=stream)
        result = [e for e in session.events(prompt) if e.get("type") == "result"][0]
        return result, asked, did

    @staticmethod
    def pick(name, **given):
        return {"call": {"id": "1", "name": name, "arguments": given}}

    def test_a_tool_is_used_and_then_reported(self):
        timer = self.pick("set_timer", minutes=10)
        result, asked, did = self.ask(timer, self.pick("just_answer"), {"text": "Your timer is set for 10 minutes."})
        self.assertEqual(did, [("set_timer", {"minutes": 10})])
        self.assertEqual(result["result"], "Your timer is set for 10 minutes.")
        self.assertEqual([choice for choice, *_ in asked], ["required", "required", "none"])
        self.assertTrue({"set_timer", "just_answer", "stay_silent"} <= set(asked[0][2]))
        self.assertLess(len(asked[0][2]), 20)
        self.assertTrue(asked[0][1][-1]["content"].endswith("set a timer for ten minutes"))      # (the time and the screen go first)

    def test_a_tool_asked_for_after_just_answer_is_never_carried_out(self):
        volume, words = self.pick("set_volume", level=0), {"text": "Canberra."}
        result, asked, did = self.ask(self.pick("just_answer"), volume, words, prompt="[typed] what is the capital of Australia?")
        self.assertEqual((did, result["result"]), ([], "Canberra."))
        self.assertEqual(asked[-1][2], [], "asked once more, without any tools")

    def test_a_text_it_was_asked_to_write_is_not_mailed_or_remembered(self):
        for tool in (self.pick("send_email", to="mira@example.com", subject="Thanks", body="Dear Mira"), self.pick("remember", fact="Dear Mira, thank you")):
            result, _, did = self.ask(tool, {"text": "Dear Mira, thank you."}, prompt="[typed] write a thank-you note for Mira")
            self.assertEqual((did, result["result"]), ([], "Dear Mira, thank you."))
        done = self.pick("just_answer"), {"text": "Done."}
        for asked in ("Sam is vegetarian, note it", "don't forget that Ben's number is 12", "Merk dir: Sam isst kein Fleisch", "write down that Sam is vegetarian and remember it"):
            self.assertEqual(self.ask(self.pick("remember", fact="Sam is vegetarian"), *done, prompt="[typed] " + asked)[2][0][0], "remember", asked)
        self.assertEqual(self.ask(self.pick("remember", fact="Her birthday is 4 March"), *done, prompt="[typed] remember that her birthday is 4 March")[2][0][0], "remember")
        self.assertEqual(self.ask(self.pick("send_email", to="sam@example.com"), *done, prompt="[typed] email Sam@example.com that I am late")[2][0][0], "send_email")
        self.assertEqual(self.ask(self.pick("send_email", to="Sam"), *done, prompt="[typed] email Sam that I am late")[2][0][0], "send_email")
        self.assertEqual(self.ask(self.pick("send_email", to="sam@example.com"), *done, prompt="[typed] email Sam that I am late")[2], [], "it is told to ask for the address")

    def test_an_empty_answer_is_asked_for_once_more(self):
        result, asked, _ = self.ask(self.pick("just_answer"), {"text": ""}, {"text": "You are welcome."}, prompt="[typed] thanks, that's great")
        self.assertEqual((result["result"], len(asked), asked[-1][2]), ("You are welcome.", 3, []))
        self.assertEqual(len(self.ask(self.pick("just_answer"), {"text": ""}, {"text": ""}, prompt="[typed] thanks")[1]), 3, "and not for ever")

    def test_it_does_not_say_it_did_what_it_did_not_do(self):
        just, skip = self.pick("just_answer"), self.pick("media", action="next")
        result, asked, did = self.ask(just, skip, just, {"text": "Skipped."}, prompt="[spoken] skip this song")
        self.assertEqual((did, result["result"]), ([("media", {"action": "next"})], "Skipped."))
        self.assertNotIn("nothing has been done yet", str(asked[-1][1]), "the reminder is gone once it has done it")
        result, asked, did = self.ask(just, just, {"text": "I could not skip it."}, prompt="[spoken] skip this song")
        self.assertEqual(did, [])
        self.assertIn("tell the user that you could not", asked[-1][1][-1]["content"])
        self.assertEqual([m["role"] for m in asked[-1][1]].count("user"), 1)
        self.assertIn("nothing has been done yet", asked[1][1][-1]["content"])
        for _, sent, _ in asked:
            roles = [m["role"] for m in sent]
            self.assertFalse([1 for a, b in zip(roles, roles[1:]) if a == b == "user"], "some models refuse two messages from the user in a row")
        for command in ("skip this song", "open https://example.com", "set a timer for ten minutes", "turn the volume down to 30", "wake me at 9:30", "put on some beatles", "can you open spotify?", "play some jazz"):
            self.assertTrue(standin.DO.match(f"[spoken] {command}\n\n(Now: Monday.)"), command)
        for question in ("[typed] what does skip mean?", "[typed] write a note about play", "[heard] skip this song", "[typed] open with a joke and then explain gravity",
                         "[typed] turn it into a haiku: the rain falls", "[typed] play devil's advocate", "[typed] set the scene for a short story", "[typed] open question: is a tomato a fruit?",
                         "[spoken] skip the small talk, what is twelve times twelve", "[typed] play a word game with me", "[typed] turn the following into French: good evening"):
            self.assertEqual(len(self.ask(just, {"text": "Words."}, prompt=question)[1]), 2, question)

    def test_the_program_in_front_is_not_opened_because_it_is_in_front(self):
        jazz, done = self.pick("play_music", query="jazz"), (self.pick("just_answer"), {"text": "Done."})
        opened = {"call": {"id": "1", "name": "open_app", "arguments": {"name": "Notes"}}}
        self.assertEqual(self.ask(opened, {"text": "I do not know."}, prompt='[typed] what did I have for lunch?\n\n(Now: Monday. On screen, in front: "Milk - Notes" [Notes].)')[2], [])
        self.assertEqual(self.ask(jazz, opened, {"text": "Playing."}, prompt='[typed] play some jazz\n\n(Now: Monday. On screen, in front: "Milk - Notes" [Notes].)')[2], [("play_music", {"query": "jazz"})])
        self.assertEqual(len(self.ask(opened, *done, prompt='[typed] open my notes\n\n(Now: Monday. On screen, in front: "Milk - Notes" [Notes].)')[2]), 1)
        self.assertEqual(len(self.ask(opened, *done, prompt='[typed] somewhere to write, please\n\n(Now: Monday. On screen, in front: "Notes for Sam" [Mail]. Also open: "Milk" [Notes].)')[2]), 1)

    def test_what_was_said_before_is_not_repeated_with_the_request(self):
        _, asked, _ = self.ask(self.pick("just_answer"), {"text": "Dear Mira, thank you."}, prompt="Earlier in this conversation (for context only):\nUser: open the garage\n\nNow: "
                               "[typed] write Mira a thank-you note\n\n(Now: Monday. In front: Notes.)")
        self.assertIn("garage", asked[0][1][-1]["content"])
        self.assertNotIn("garage", asked[1][1][-1]["content"])
        self.assertIn("message was: [typed] write Mira a thank-you note\n\nReply", asked[1][1][-1]["content"])
        _, asked, _ = self.ask(self.pick("just_answer"), {"text": "Hello."}, prompt="Earlier in this conversation (for context only):\nUser: open the garage\n\nNow: Since your last "
                               "reply here, the coding agents reported:\n- done\n\n[typed] say hello\n\n(Now: Monday.)")
        self.assertIn("message was: [typed] say hello\n\nReply", asked[1][1][-1]["content"])

    def test_a_long_talk_fits_what_the_small_ai_has_room_for(self):
        talk = [{"role": "system", "content": "You are JARVIS."}] + [{"role": r, "content": "word " * 900} for _ in range(6) for r in ("user", "assistant")]
        for last in ("and now?", "start " + "long " * 9000 + "end", "शुरू " + "नमस्ते " * 6000 + "अंत"):
            sent = standin.fit([*talk, {"role": "user", "content": last}])
            self.assertEqual((sent[0]["role"], sent[1]["role"]), ("system", "user"))
            self.assertTrue(sent[-1]["content"].startswith(last[:5]) and sent[-1]["content"].endswith(last[-3:]))
            self.assertLess(sum(len(m["content"].encode("utf-8")) for m in sent), standin.ROOM + 200)
        self.assertGreater(len(standin.fit([*talk, {"role": "user", "content": "and now?"}])), 2, "the latest talk is kept")

    def test_words_instead_of_a_choice_are_not_shown_as_done(self):
        result, asked, did = self.ask({"text": "Timer set."}, {"text": "Timer set."}, {"text": "I have not set a timer."})
        self.assertEqual((did, result["result"]), ([], "I have not set a timer."))
        self.assertIn("You did not do it", asked[2][1][-1]["content"])
        self.assertIn("set a timer for ten minutes", asked[2][1][-1]["content"])      # (asked again, or it answers something else)

    def test_the_same_thing_twice_is_done_once(self):
        timer = self.pick("set_timer", minutes=10)
        result, _, did = self.ask(timer, timer, {"text": "Done."})
        self.assertEqual((len(did), result["result"]), (1, "Done."))

    def test_silence_only_for_what_was_overheard(self):
        result, *_ = self.ask(self.pick("stay_silent"), prompt="[heard] pass me the salt")
        self.assertEqual(result["result"], standin.MARK)
        result, *_ = self.ask(self.pick("stay_silent"), {"text": "Hello."}, prompt="[typed] hello")
        self.assertEqual(result["result"], "Hello.")


if __name__ == "__main__":
    unittest.main()
