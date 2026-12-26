"""JARVIS's own window is kept from programs that work for an AI, and a saved sign-in belongs to the page that is really there."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from jcc import aimark, jobrunner, peer, policy, webview
from tests.test_gui import GuiTestCase

ASK = ("import urllib.request as u,urllib.error as e\n"
       "try: print('GOT', 'X-JCC' in u.build_opener(u.ProxyHandler({{}})).open('http://127.0.0.1:{port}/',timeout=20).read().decode() or True)\n"
       "except e.HTTPError as x: print('REFUSED', x.code, x.read().decode())\n")


@unittest.skipIf(aimark.for_ai(os.getpid()), "started by an AI of JARVIS itself, where its window is kept from nobody")
class TestTheWindowIsKept(GuiTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory(prefix="jcc-empty-")      # (a program run where others leave files could take one of them for its own)
        self.addCleanup(folder.cleanup)
        self.empty = Path(folder.name)

    def ask(self):
        return [sys.executable, "-c", ASK.format(port=self.port)]

    def test_its_owners_own_programs_get_it(self):
        self.assertIn("GOT", subprocess.run(self.ask(), capture_output=True, text=True, timeout=60).stdout)

    def test_a_coding_jobs_programs_do_not(self):
        code, said = jobrunner.run_process(self.ask(), self.empty, dict(os.environ), 60)
        self.assertIn("REFUSED 403", said)
        self.assertNotIn(self.state.token, said)

    def test_an_assistants_programs_do_not_however_the_command_is_written(self):
        from jcc.assistant import Session
        hidden = f"exec(bytes.fromhex('{self.ask()[2].encode().hex()}'))"
        # The AI's program starts the command as JARVIS's run_command does.
        ai = f"import sys,json;sys.path.insert(0,{str(Path(__file__).parents[1])!r});from jcc import voice_tools as v\n" \
             f"import subprocess;print(json.dumps({{'type':'result','said':subprocess.run([sys.executable,'-c',{hidden!r}],capture_output=True,text=True).stdout}}))"
        session = Session([sys.executable, "-c", ai], None, dict(os.environ))
        self.addCleanup(session.proc.stdin.close)
        self.addCleanup(session.proc.wait)
        said = session.proc.stdout.read()
        session.proc.stdout.close()
        self.assertIn("REFUSED 403", said)

    @unittest.skipUnless(os.name == "nt", "only Windows has jobs")
    def test_a_program_may_start_a_helper_outside_its_job_and_is_still_known(self):
        helper = "import subprocess,sys;print('CODE',subprocess.run([sys.executable,'-c','raise SystemExit(5)'],creationflags=0x01000000).returncode)"
        plain = subprocess.run([sys.executable, "-c", helper], capture_output=True, text=True, timeout=60).stdout
        if "CODE 5" not in plain:
            self.skipTest("what runs these tests does not allow it itself")
        self.assertIn("CODE 5", jobrunner.run_process([sys.executable, "-c", helper], self.empty, dict(os.environ), 60)[1])
        for flags in (0, 0x01000000):                # (outside the job, as Windows starts the Python from its Store: what started it still tells)
            inner = f"import subprocess,sys;print(subprocess.run([sys.executable,'-c',{self.ask()[2]!r}],capture_output=True,text=True,creationflags={flags}).stdout)"
            self.assertIn("REFUSED 403", jobrunner.run_process([sys.executable, "-c", inner], self.empty, dict(os.environ), 60)[1])

    @unittest.skipIf(os.name == "nt", "Windows keeps the mark on the program itself, whatever it is started with")
    def test_clean_surroundings_do_not_help(self):
        inner = f"import subprocess,sys;print(subprocess.run([sys.executable,'-c',{self.ask()[2]!r}],env={{'PATH':'/usr/bin'}},capture_output=True,text=True).stdout)"
        self.assertIn("REFUSED 403", jobrunner.run_process([sys.executable, "-c", inner], self.empty, dict(os.environ), 60)[1])

    def test_one_left_behind_by_the_program_that_started_it_is_still_known(self):
        folder = tempfile.TemporaryDirectory(prefix="jcc-left-")
        self.addCleanup(folder.cleanup)
        out = Path(folder.name) / "left.txt"
        late = f"import time,sys;time.sleep(1.5);sys.stdout=open({str(out)!r},'w')\n{self.ask()[2]}\nsys.stdout.close()"
        inner = f"import subprocess,sys;subprocess.Popen([sys.executable,'-c',{late!r}],stdin=-3,stdout=-3,stderr=-3,**({{}} if sys.platform=='win32' else {{'start_new_session':True}}))"
        jobrunner.run_process([sys.executable, "-c", inner], self.empty, dict(os.environ), 60)
        until = time.monotonic() + 20
        while time.monotonic() < until and not (out.exists() and out.read_text()):
            time.sleep(.1)
        self.assertIn("REFUSED 403", out.read_text())

    def test_who_is_refused_is_told_what_to_do_and_that_jarvis_runs(self):
        from unittest import mock
        from jcc import desktop
        with mock.patch.object(aimark, "refuses", return_value=True):
            status, page = self.req("GET", "/", token=False)
            self.assertEqual(status, 403)
            self.assertIn("open JARVIS from its own icon", page)
            self.assertNotIn(self.state.token, page)
            with mock.patch.object(desktop, "URL", f"http://127.0.0.1:{self.port}/"):
                self.assertTrue(desktop.ready(), "otherwise a second JARVIS would be started")

    def test_a_caller_that_cannot_be_told_is_not_locked_out(self):
        from unittest import mock
        with mock.patch.object(peer, "caller", return_value=None):
            self.assertIn("GOT", subprocess.run(self.ask(), capture_output=True, text=True, timeout=60).stdout)


class TestTheDesktop(unittest.TestCase):
    def test_what_its_owner_opens_from_a_desktop_an_ai_restarted_is_the_owners(self):
        #         desktop 10 -> JARVIS 20 -> its service 21 -> an AI 30 -> its command 31 -> the new desktop 40 -> JARVIS 50 -> its page 51
        parents = {20: 10, 21: 20, 30: 21, 31: 30, 40: 31, 50: 40, 51: 50, 60: 31, 61: 99}
        marks = {30, 31, 40, 50, 51, 60, 61}
        by_hand = lambda pid, shell: aimark._opened_by_hand(pid, lambda: shell, marks.__contains__, parents)
        self.assertTrue(by_hand(51, 40))
        self.assertFalse(by_hand(60, 40), "another command of that AI")
        self.assertFalse(by_hand(31, 10), "what an AI starts leads up to the first desktop as well")
        self.assertFalse(by_hand(61, 40), "what started it has gone")
        self.assertFalse(by_hand(51, 0), "no desktop to be seen")

    def test_nobody_is_kept_out_when_windows_gives_no_mark_to_ask_for(self):
        from unittest import mock

        class Kernel:                                # Windows, where every program is in some job of its own
            def __init__(self, job):
                self.job = job

            def CreateJobObjectW(self, _, name):
                return self.job

            def SetInformationJobObject(self, job, kind, limits, size):
                told.append((job, kind, int.from_bytes(bytes(limits)[16:20], "little"), size))
                return 1

            def OpenProcess(self, *_):
                return 5

            def IsProcessInJob(self, process, job, said):
                said._obj.value = job in (None, 7)   # (None asks: in any job at all?)
                return 1

            def CloseHandle(self, _):
                return 1
        for job, marked in ((None, False), (7, True), (8, False)):
            told = []
            with mock.patch.object(aimark, "_job", None), mock.patch.object(aimark, "_kernel", lambda job=job: Kernel(job)):
                self.assertIs(aimark._in_job(123), marked, job)
                self.assertEqual([one[:3] for one in told], [(job, 9, 0x800)] if job else [], "and its programs may leave it")

    def test_a_program_windows_will_not_mark_is_remembered(self):
        from unittest import mock
        since, assigned = {5: 100, 6: 200}, 0
        kernel = SimpleNamespace(CreateJobObjectW=lambda *_: 7, SetInformationJobObject=lambda *_: 1, GetProcessId=lambda handle: handle - 1000,
                                 AssignProcessToJobObject=lambda *_: assigned)
        with mock.patch.object(aimark, "os", SimpleNamespace(name="nt")), mock.patch.object(aimark, "_kernel", lambda: kernel), \
             mock.patch.object(aimark, "_job", None), mock.patch.object(aimark, "_outside", {}), \
             mock.patch.object(aimark, "_since", lambda pid: since.get(pid, 0)), mock.patch.object(aimark, "_in_job", lambda pid: False):
            aimark.mark(1005)
            self.assertTrue(aimark._marked(5))
            self.assertFalse(aimark._marked(6), "its owner's")
            since[5] = 300
            self.assertFalse(aimark._marked(5), "another program that was given the same number later")
            aimark.mark(1006)
            self.assertEqual(aimark._outside, {6: 200}, "those that have ended are forgotten")
            aimark.mark(1009)
            self.assertEqual(aimark._outside, {6: 200}, "one that has already ended is not kept")
            assigned, since[8] = 1, 400
            aimark.mark(1008)
            self.assertEqual(aimark._outside, {6: 200}, "one that carries the mark need not be remembered")

    def test_the_process_of_a_coding_job_is_marked_as_well(self):
        from unittest import mock
        from jcc import jobs
        with mock.patch.object(jobs.subprocess, "Popen", return_value=SimpleNamespace(pid=5, _handle=1005)), mock.patch.object(aimark, "mark") as marked:
            jobs.detached_spawn([sys.executable], Path.cwd(), {})
        marked.assert_called_once_with(1005)

    def test_a_program_windows_left_unmarked_is_known_by_what_started_it(self):
        #         desktop 10 -> JARVIS 20 -> its service 21 -> an AI 30 -> its command 31 -> a Python from the Store 32 -> its helper 33
        parents = {10: 5, 20: 10, 21: 20, 22: 20, 30: 21, 31: 30, 32: 31, 33: 32, 40: 10, 41: 40, 50: 31, 51: 50, 60: 31, 61: 60, 70: 99}
        since = {5: 1, 10: 2, 20: 3, 21: 4, 22: 5, 30: 6, 31: 7, 32: 8, 33: 9, 40: 3, 41: 4, 50: 6, 51: 9, 60: 8, 61: 9, 70: 9}
        def ai(pid, shell=10, marks=frozenset({30, 31}), **other):
            return aimark._for_ai_on_windows(pid, lambda: shell, marks.__contains__, {**parents, **other.get("parents", {})},
                                             lambda one: {**since, **other.get("since", {})}.get(one, 0))
        self.assertTrue(ai(31) and ai(32) and ai(33))
        for pid, whose in ((22, "JARVIS's own window"), (21, "JARVIS itself"), (41, "a terminal opened from the desktop"), (70, "what started it has gone"), (12345, "unknown to Windows")):
            self.assertFalse(ai(pid), whose)
        self.assertFalse(ai(51), "its starter's number once belonged to another program: 31 is younger than 50")
        self.assertFalse(ai(33, since={32: 0}), "a starter that cannot be asked")
        self.assertFalse(ai(33, since={33: 0}), "or a caller")
        self.assertFalse(ai(33, parents={31: 32}, since={31: 8}, marks=frozenset()), "a way up that never ends")
        self.assertFalse(ai(33, parents={33: 0}), "Windows does not say what started it")
        self.assertFalse(ai(61, shell=60, marks=frozenset({30, 31, 60, 61})), "opened from a desktop an AI has started again")
        self.assertFalse(ai(61, shell=60, marks=frozenset({30, 31, 60})), "the same, for a program from the Store")
        self.assertFalse(ai(61, shell=60), "the same, when that desktop itself was left unmarked")

    @unittest.skipUnless(os.name == "nt", "only Windows marks a program for good")
    def test_windows_says_which_program_that_is(self):
        from jcc import shutdown
        shell, rows = aimark._desktop(), {row["pid"]: row for row in shutdown._asked_of_windows()}
        self.assertEqual(rows[os.getpid()]["ppid"], os.getppid())
        if shell:                                    # (a computer that only runs tests may show no desktop)
            self.assertEqual(rows[shell]["name"].lower(), "explorer.exe")
            self.assertFalse(aimark.for_ai(shell))
        self.assertTrue(0 < aimark._since(os.getppid()) <= aimark._since(os.getpid()))
        self.assertEqual(aimark._since(0), 0)


class TestTheCommand(unittest.TestCase):
    def test_a_command_that_names_jarviss_address_is_refused_in_every_mode(self):
        port = policy.PORT
        for level in policy.LEVELS:
            for command in (f"curl http://127.0.0.1:{port}/", f"python -c \"import urllib.request as u;print(u.urlopen('http://localhost:{port}/').read())\"",
                            f"nc 127.0.0.1 {port}", f"python -c \"import socket;socket.create_connection(('127.0.0.1',{port}))\"", "type %LOCALAPPDATA%\\JARVISCommand\\tray-key"):
                self.assertEqual(policy.decide("run_command", {"command": command}, policy.Context(level=level)).verdict, policy.DENY, (level, command))
        for command in ("python -m http.server 8000", "curl http://localhost:3000/", f"echo {port}"):
            self.assertNotEqual(policy.decide("run_command", {"command": command}, policy.Context()).verdict, policy.DENY, command)


class Line:
    """What the hidden browser says, one message after another."""
    def __init__(self, *said):
        self.said = [json.dumps(one) for one in said]

    def receive(self):
        if not self.said:
            raise OSError
        return self.said.pop(0)

    def send(self, text):
        return None


class Store(dict):
    set, delete = dict.__setitem__, dict.pop

    def __bool__(self):                            # (empty as well: the real key store must never be used instead)
        return True


BANK, SHOP = "https://bank.example", "https://shop.example"


class TestWhoseSignIn(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="jcc-whose-")
        self.addCleanup(folder.cleanup)
        self.store = Store()
        self.view = webview.WebView(SimpleNamespace(state_dir=Path(folder.name)), self.store)
        self.asked = []
        self.view.call = lambda method, params=None, **_: self.asked.append((params or {}).get("expression", "")) or {"result": {"value": self.answer}}
        self.answer = True

    def hear(self, *said):
        self.view._listen(Line(*said))

    def page(self, url, frame="main", context=1):
        self.hear({"method": "Page.frameNavigated", "params": {"frame": {"id": frame, "url": url + "/in"}}},
                  {"method": "Runtime.executionContextCreated", "params": {"context": {"id": context, "origin": url, "auxData": {"frameId": frame}}}})

    def typed(self, word, context=1, user="ann"):
        self.hear({"method": "Runtime.bindingCalled", "params": {"name": "jarvisLogin", "executionContextId": context, "payload": json.dumps({"u": user, "p": word})}})

    def test_a_page_inside_the_page_does_not_say_where_we_are(self):
        self.page(SHOP)
        self.hear({"method": "Page.navigatedWithinDocument", "params": {"frameId": "inside", "url": BANK + "/#x"}})
        self.assertEqual(webview.site_of(self.view.url), "shop.example")
        self.hear({"method": "Page.navigatedWithinDocument", "params": {"frameId": "main", "url": SHOP + "/next"}})
        self.assertEqual(self.view.url, SHOP + "/next", "the page itself does")

    def test_what_is_typed_is_offered_for_the_page_it_was_typed_in(self):
        self.page(SHOP)
        self.view.url = BANK + "/"                 # the next address is in the bar, the last page is still there
        self.typed("made up one")
        self.assertEqual(self.view.offer["site"], "shop.example")

    def test_filling_asks_the_page_where_it_is(self):
        self.store["web/bank.example"] = json.dumps({"u": "ann", "p": "made up"})
        self.page(BANK)
        self.view.login("fill")
        self.assertIn(json.dumps(BANK), self.asked[-1])
        self.assertIn("location.origin", self.asked[-1])
        self.answer = "elsewhere"
        with self.assertRaisesRegex(ValueError, "still changing"):
            self.view.login("fill")
        self.assertEqual([webview.origin_of(a) for a in ("https://A.example:443/x", "http://127.0.0.1:81/", "http://[::1]:9/", "https://u:p@b.example/")],
                         ["https://a.example", "http://127.0.0.1:81", "http://[::1]:9", "https://b.example"])

    def test_a_replaced_sign_in_can_be_used_again(self):
        self.page(BANK)
        self.typed("made up old")
        self.view.login("save")
        self.typed("made up new", user="bob")
        self.assertTrue(self.view.snapshot(-1)["login_offer"]["replaces"])
        self.view.login("save")
        self.assertEqual(json.loads(self.store["web/bank.example"])["p"], "made up new")
        self.view.known = {}                       # (as after a restart)
        self.view.login("previous")
        self.assertIn('"made up old"', self.asked[-1])
        self.assertIn('"ann"', self.asked[-1])
        kept = json.loads(self.store["web/bank.example"])
        self.assertEqual((kept["p"], kept["old"]["p"]), ("made up old", "made up new"), "neither is lost")

    def test_the_one_before_goes_after_a_while(self):
        self.store["web/bank.example"] = json.dumps({"u": "ann", "p": "new", "old": {"u": "ann", "p": "old", "at": time.time() - webview.PREVIOUS_FOR - 1}})
        self.page(BANK)
        with self.assertRaises(ValueError):
            self.view.login("previous")

    def test_when_the_store_refuses_nothing_is_lost(self):
        self.store["web/bank.example"] = first = json.dumps({"u": "ann", "p": "old"})
        self.page(BANK)
        self.typed("new")

        def full(name, value):
            raise RuntimeError("full")
        self.view.store = SimpleNamespace(get=self.store.get, set=full, delete=self.store.pop)
        with self.assertRaises(ValueError):
            self.view.login("save")
        self.assertEqual(self.store["web/bank.example"], first)


if __name__ == "__main__":
    unittest.main()
