"""JARVIS never loses what a file holds because its AI did not see it: a long file it read only partly, or a file its owner
changed in the meantime. Through the real tools, the real gate and the real undo."""
import threading
import time
from unittest import mock

from jcc import assistant, phone_link, standin
from jcc.chats import Chats
from jcc.voice_tools import Refused, Toolbox
from tests.test_gui import GuiTestCase
from tests.test_phone_link import ME

LONG = "".join(f"Line {n}: made up words\n" for n in range(2500))
MODES = ("all", "risky", "edits", "sending", "bypass")


class TestKeepFileText(GuiTestCase):
    def setUp(self):
        super().setUp()
        self.agent, self.folder, self.during = self.state.assistant, self.state.cfg.vault / "Notes", None
        self.folder.mkdir(parents=True, exist_ok=True)

    def box(self, level="risky", phone=""):
        """The tools of a new chat. Its owner says yes to everything; self.asked is what they were asked."""
        self.asked, chat = [], Chats(self.state.cfg).create("x")["id"]
        turn = assistant.Turn("t" + chat, chat, "haiku", False, None)
        turn.session, turn.phone, turn.options = mock.Mock(id="s" + chat), phone, assistant.settings(self.state.cfg)
        self.agent.turns[chat], self.agent.session_chat["s" + chat] = turn, chat
        real = assistant.settings

        def service(op, body):
            got = []

            def work():
                with mock.patch.object(assistant, "settings", lambda cfg: {**real(cfg), "ask": level}):
                    got.append(self.state.voice_tool({"op": op, "session": "s" + chat, **body}))
            worker = threading.Thread(target=work, daemon=True)
            worker.start()
            end = time.time() + 20
            while worker.is_alive() and time.time() < end:
                worker.join(0.02)
                for ident, row in list(self.agent.pending.items()):
                    self.asked.append(row["question"])
                    if self.during:
                        self.during()
                    self.agent.decide(ident, True)
            return got[0]
        return Toolbox(service=service)

    def refused(self, what, *args):
        with self.assertRaises(Refused) as why:
            what(*args)
        return str(why.exception)

    def test_a_long_file_is_only_written_back_once_all_of_it_was_read(self):
        for level, phone in [(level, "") for level in MODES] + [("bypass", ME)]:
            with self.subTest(level=level, phone=bool(phone)):
                if phone:
                    phone_link._change(self.state.cfg, ME, name="Phone", added=1, level="computer", keys=[], removed=False)
                box, note = self.box(level, "computer" if phone else ""), self.folder / "long.md"
                note.write_text(LONG, "utf-8")
                first = box.read_file(str(note))
                self.assertIn("NOT the whole file", first)
                self.assertIn("start=20000", first)
                self.assertIn("you have read 20000 of", self.refused(box.write_file, str(note), first))
                box.read_file(str(note), 40_000)                       # (a part with a gap before it is not all of it)
                self.assertIn("start=20000", self.refused(box.write_file, str(note), first))
                self.assertEqual(note.read_text("utf-8"), LONG)
                self.assertEqual([q for q in self.asked if "replace" in q or "write" in q], [], "nobody is asked about what is not going to be done")
                whole, at = "", 0
                while at < len(LONG):
                    part = box.read_file(str(note), at).split("\n\n[NOT the whole")[0]
                    whole, at = whole + part, at + len(part)
                self.assertEqual(whole, LONG)
                self.assertIn("Saved", box.write_file(str(note), whole + "one more"))
                self.assertEqual(note.read_text("utf-8"), LONG + "one more")

    def test_a_file_changed_by_its_owner_is_read_again_and_then_asked_about(self):
        for level, phone in [(level, "") for level in MODES] + [("bypass", ME)]:
            for wrote in (True, False):                                # (JARVIS wrote it, or only read it)
                with self.subTest(level=level, phone=bool(phone), wrote=wrote):
                    if phone:
                        phone_link._change(self.state.cfg, ME, name="Phone", added=1, level="computer", keys=[], removed=False)
                    box, note = self.box(level, "computer" if phone else ""), self.folder / f"{level}{bool(phone)}{wrote}.md"
                    if wrote:
                        box.write_file(str(note), "by JARVIS")
                    else:
                        note.write_text("by its owner", "utf-8")
                        box.read_file(str(note))
                    note.write_text("MY OWN LINE", "utf-8")
                    self.asked.clear()
                    for _ in range(2):                                 # (trying again without reading changes nothing)
                        self.assertIn("Read it again", self.refused(box.write_file, str(note), "new"))
                    self.assertEqual((note.read_text("utf-8"), self.asked), ("MY OWN LINE", []))
                    box.read_file(str(note))
                    self.asked.clear()
                    box.write_file(str(note), "MY OWN LINE and new")
                    self.assertEqual(len(self.asked), 0 if level == "bypass" and not phone else 1, "asked, unless its owner chose never to be")

    def test_a_change_while_the_question_is_open_is_kept(self):
        box, note = self.box(), self.folder / "open.md"
        note.write_text("before", "utf-8")
        self.during = lambda: note.write_text("typed meanwhile", "utf-8")
        self.assertIn("while the user was being asked", self.refused(box.write_file, str(note), "new"))
        self.assertEqual(note.read_text("utf-8"), "typed meanwhile")

    def test_what_jarvis_alone_wrote_is_still_rewritten_without_asking(self):
        box, note = self.box(), self.folder / "own.md"
        for text in ("one", LONG, "three"):
            box.write_file(str(note), text)
        self.assertEqual((note.read_text("utf-8"), self.asked), ("three", []))

    def test_a_part_and_its_last_line_fit_in_what_the_other_ais_are_given(self):
        seen = {}

        def popen(argv, env=None, **_):
            seen.update(env)
            raise OSError
        with self.assertRaises(OSError):
            standin.ToolHelper(1, "k", "s", self.tmp, True, popen=popen)
        note = self.folder / "long.md"
        note.write_text(LONG, "utf-8")
        with mock.patch.dict("os.environ", {"JCC_VOICE_READS": seen["JCC_VOICE_READS"]}):
            box = self.box()
        self.assertLess(len(box.read_file(str(note), 5500)), 6000)
        self.assertIn("NOT the whole file", box.read_file(str(note))[:6000])

    def test_an_ai_that_only_sees_the_start_of_what_it_read_before_reads_it_again(self):
        note = self.folder / "short.md"
        note.write_text("wood, nails\n" * 100, "utf-8")
        with mock.patch.dict("os.environ", {"JCC_VOICE_READS": "5500"}):
            box = self.box()
        turn = next(iter(self.agent.turns.values()))
        whole = box.read_file(str(note))
        box.write_file(str(note), whole + "glue")
        turn.id, box._turn_at = "the next request", 0
        self.assertIn("read 0 of", self.refused(box.write_file, str(note), whole[:400] + " …"))
        box.write_file(str(note), box.read_file(str(note)) + ", paint")
        self.assertTrue(note.read_text("utf-8").endswith("nails\nglue, paint"))

    def test_a_long_file_read_in_part_by_tools_that_were_started_anew_since(self):
        note = self.folder / "long.md"
        note.write_text(LONG, "utf-8")
        part = self.box("bypass").read_file(str(note))
        self.assertIn("not read it here", self.refused(self.box("bypass").write_file, str(note), part))
        self.assertEqual(note.read_text("utf-8"), LONG)

    def test_what_the_ai_was_not_shown_is_not_written_over(self):
        for name, held, why in (("wifi.md", "wifi password: made-up-pass1\nbuy milk".encode(), "password or key"), ("old.txt", "Café £5".encode("cp1252"), "UTF-8")):
            box, note = self.box("bypass"), self.folder / name
            note.write_bytes(held)
            self.assertIn(why, self.refused(box.write_file, str(note), box.read_file(str(note)) + "\neggs"))
            self.assertEqual(note.read_bytes(), held)
