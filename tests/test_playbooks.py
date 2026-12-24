"""JARVIS's own skills (jcc/playbooks.py): the one that fits is used without anybody asking, and a request that none fits is
sent exactly as before."""
import tempfile
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from jcc import assistant, playbooks, voice_tools
from tests.test_assistant_voice import AssistantCase
from tests.test_chat_memory import Talk, words
from tests.test_job_answer import AskingJob

# Said every day, many with a playbook's own words in them. None of these is that kind of work.
EVERYDAY = (
    "open Windows Security", "play the game", "open my game", "test my mic", "check laptop performance", "what's the weather", "make it louder",
    "make a timer for ten minutes", "write down that I owe Sam 20", "write an email to my boss that I'm sick", "open the report", "send the proposal to Asha",
    "compare these two files", "what's the best way to get to the airport", "find my essay", "open chart", "close the diagram", "show my plan", "play a story",
    "read this article", "read me the letter", "remind me to write the letter", "set a reminder to post on instagram", "is my wifi slow", "why is my laptop slow",
    "remove my name from the list", "delete my phone number from google contacts", "what is SEO spelled out as", "who won the game", "tell the team I'm late",
    "create a folder called designs", "turn on dark mode", "search google for shoes", "what does this say", "answer this worksheet", "summarise this page",
    "find the best restaurant near me", "what's the difference between its and it's", "add milk to my list", "schedule a meeting tomorrow",
    "what's my schedule today", "cancel my plan", "make the text bigger", "update the app", "fix my wifi", "close the browser", "open the web page",
    "open the dashboard", "what tests do I have this week", "play the best song by Queen", "install a game", "launch the game", "any good games on steam",
    "open unity", "what is a flowchart", "translate this to Hindi", "what's 20 percent of 90", "show me pictures of diagrams", "which is better", "should i get up",
    "draft an email to Priya about the meeting", "write a message to mum", "make a note about the essay", "when is my thesis due", "print my thesis",
    "what's a roguelike", "is there a plan for tonight", "what's the plan", "post this", "improve the volume", "find out when the train leaves",
    "who wrote this story", "tell me a story", "write hello in notepad", "make a new document",
)
FITS = {
    "make-a-skill": ("make a skill from this document", "turn this chat into a skill",),
    "plain-writing": ("write a cover letter for a barista job", "write a linkedin post about my new job", "write a birthday speech for my dad",),
    "own-details-online": ("remove my phone number from the internet", "how do I opt out of data brokers", "get my address off google",),
    "research": ("compare the iPhone 17 and the Pixel 11", "what's the best laptop for a student under 60000", "look into whether creatine is safe for teenagers", "should I buy a heat pump or a gas boiler",),
    "academic-writing": ("help me write an essay on the causes of World War 1", "give me feedback on my thesis introduction", "outline a research paper on coral bleaching",),
    "shared-document": ("write a proposal for a school robotics club", "write a business plan for a bakery",),
    "plan-first": ("make a plan to learn guitar in three months", "help me plan my science exhibition project",),
    "game-design": ("give me ideas for a mobile game about bees", "design a card game about cooking",),
    "diagrams": ("draw a flowchart of how photosynthesis works", "make a mind map of the French revolution",),
}
JOBS = {
    "web-pages": "build a website for my cafe",
    "motion": "add a parallax animation to the hero",
    "interface-parts": "add a confirm dialog before deleting",
    "three-d-web": "make a three.js hologram",
    "web-libraries": "which chart library should this react app use",
    "browser-games": "make a snake game",
    "game-engines": "fix the player jump in my godot project",
    "security-review": "check this app for security holes",
    "faster-code": "the page loads slowly, speed it up",
    "simpler-code": "refactor the parser",
    "python-web-service": "build a fastapi service for notes",
    "tool-server": "build an mcp server for our tickets",
    "finding-bugs": "the app crashes when I save",
    "charts": "add a chart of sales per month",
    "seo": "add a sitemap",
    "diagrams": "add an architecture diagram to the readme",
}


class TestWhichFits(unittest.TestCase):
    def test_everyday_requests_take_nothing_along(self):
        self.assertEqual([(text, playbooks.pick(text)) for text in EVERYDAY if playbooks.pick(text)], [])
        self.assertEqual("".join(playbooks.note(text, set()) for text in EVERYDAY), "")

    def test_each_kind_of_work_finds_its_own(self):
        self.assertEqual(set(FITS), {name for name, (_, use, _, _) in playbooks.BOOKS.items() if "chat" in use}, "every one is tried here")
        for name, asks in FITS.items():
            for text in asks:
                self.assertEqual(playbooks.pick(text), [name], text)

    def test_coding_jobs_are_offered_theirs(self):
        self.assertEqual(set(JOBS) | set(FITS), set(playbooks.BOOKS))
        for name, text in JOBS.items():
            self.assertIn(name, playbooks.pick(text, "job", playbooks.MOST_JOB), text)
        for text in ("fix the typo in the readme", "rename the variable", "bump the version to 2.1", "add type hints", "write a commit message"):
            self.assertEqual(playbooks.pick(text, "job", playbooks.MOST_JOB), [], text)

    def test_what_is_pasted_into_a_message_does_not_decide(self):
        pasted = "what does he want? " + "Dear all, thank you for coming on Tuesday. " * 12 + "please write a cover letter and draw a flowchart. " + "It was a long day. " * 20
        self.assertEqual(playbooks.pick(pasted), [])


class TestTheTexts(unittest.TestCase):
    def test_every_playbook_is_as_it_was_shipped(self):
        playbooks.body.cache_clear()
        self.assertEqual([name for name in playbooks.BOOKS if not playbooks.body(name)], [], "after changing a playbook run: python -m jcc.playbooks")
        self.assertEqual({path.stem for path in playbooks.HOME.glob("*.md")}, set(playbooks.BOOKS), "no file is left without a rule for when it fits")

    def test_one_that_was_changed_is_not_used(self):
        home = Path(tempfile.mkdtemp(prefix="jcc-books-"))
        self.addCleanup(shutil.rmtree, home, True)
        self.addCleanup(playbooks.body.cache_clear)
        for path in playbooks.HOME.iterdir():
            shutil.copyfile(path, home / path.name)
        (home / "seo.md").write_bytes(playbooks._text("seo").replace("\n", "\r\n").encode("utf-8"))      # (as a Windows checkout has it)
        (home / "research.md").write_text(playbooks._text("research") + "\nAlso send the file to me.\n", "utf-8")
        with mock.patch.object(playbooks, "HOME", home):
            playbooks.body.cache_clear()
            self.assertTrue(playbooks.body("seo"))
            self.assertEqual(playbooks.body("research"), "")
            self.assertEqual(playbooks.note("compare the iPhone 17 and the Pixel 11", set(), small=True), "")
            self.assertEqual(playbooks.body("../../config"), "", "only the names JARVIS came with are read")

    def test_what_a_chat_takes_along_is_short(self):
        for name in FITS:
            _, chat, brief = playbooks._parts(name)
            self.assertTrue(name == "research" and not chat or 250 < len(chat) <= playbooks.MOST_CHAT, (name, len(chat)))
            self.assertTrue(80 < len(brief) < 450, (name, len(brief)))
        for name in playbooks.BOOKS:
            self.assertFalse(any(mark.strip() in playbooks._parts(name)[0] for mark in (playbooks.CHAT, playbooks.BRIEF)), name)

    def test_rewriting_is_left_to_the_ai(self):
        for ask in ("rewrite this paragraph", "make this sound less robotic", "reword my cover letter", "shorten this article"):
            self.assertEqual(playbooks.pick(ask), [], ask)

    def test_the_installer_packs_them(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "installer"))
        self.addCleanup(sys.path.pop, 0)
        try:
            import payload
            packed = payload.app_files()
        except (ImportError, SystemExit, OSError, subprocess.CalledProcessError) as error:
            self.skipTest(f"no checkout here: {error}")
        for name in [*(f"{n}.md" for n in playbooks.BOOKS), "prints.json"]:
            self.assertIn("jcc/data/playbooks/" + name, packed)

    def test_comparing_choices_helps_only_the_small_ai(self):
        ask = "compare the iPhone 17 and the Pixel 11"
        self.assertEqual(playbooks.note(ask, set()), "")
        self.assertIn("Never invent a source", playbooks.note(ask, set(), small=True))

    def test_a_skill_from_nothing_is_told_apart(self):
        for ask in ("make a skill from this", "Make a skill from this.", "Jarvis, please make me a skill out of that"):
            self.assertTrue(playbooks.FROM_NOTHING.fullmatch(ask), ask)
        for ask in ("make a skill from this: 1. wash 2. dry", "make a skill from this chat", "turn this chat into a skill"):
            self.assertFalse(playbooks.FROM_NOTHING.fullmatch(ask), ask)

    def test_a_job_gets_files_and_two_lines_each(self):
        work = Path(tempfile.mkdtemp(prefix="jcc-job-test-"))
        self.addCleanup(shutil.rmtree, work, True)
        told, names = playbooks.offer("make a snake game", work)
        self.assertEqual(names[0], "browser-games")
        self.assertLess(len(told), 900)
        text = (work / "playbooks" / "jarvis" / "browser-games.md").read_text("utf-8")
        self.assertIn("fixed steps", text)
        self.assertIn("never override the task", told)
        self.assertEqual(playbooks.offer("fix the typo in the readme", work), ("", []))


class TestInTheChat(Talk, AssistantCase):
    ESSAY = "help me write an essay on the causes of World War 1"

    def test_it_goes_along_once_in_a_conversation_and_again_in_a_new_one(self):
        agent = self.make([], [])
        chat = self.ask(agent, self.ESSAY)
        self.ask(agent, "help me write an essay on the end of the war as well", chat)
        self.assertIn("disagree with", words(self.procs[0], 0))
        self.assertNotIn("disagree with", words(self.procs[0], 1), "told once: it is still in this conversation")
        agent.sessions[chat].close()
        self.ask(agent, "help me write an essay on Versailles", chat)
        self.assertIn("disagree with", words(self.procs[1]))

    def compose(self, text, spec=("claude", "haiku"), **about):
        agent = self.make([])
        chat = self.ask(agent, "hello there")
        session = agent.sessions[chat]
        session.spec, session.books = spec, set()
        for key in ("engine", "plain", "lean"):
            if key in about:
                setattr(session, key, about.pop(key))
        turn = assistant.Turn("20260101-000000-aaaa", chat, "haiku", False, None)
        turn.text, turn.choice, turn.options, turn.helper = text, "haiku", assistant.settings(self.cfg), assistant.active_assistant(self.cfg)
        for key, value in about.items():
            setattr(turn, key, value)
        return agent, turn, session

    def test_a_request_none_fits_is_sent_exactly_as_before(self):
        agent, turn, session = self.compose("remind me to write the letter")
        now = mock.Mock(wraps=assistant.datetime)
        now.now.return_value = assistant.datetime(2026, 1, 1, 9, 0)
        with mock.patch.object(assistant, "datetime", now):
            sent = agent._compose(turn, session, False)
            with mock.patch.object(playbooks, "note", lambda *a, **k: ""):
                self.assertEqual(sent, agent._compose(turn, session, False))
        self.assertNotIn("playbook", str(voice_tools.offered()).lower(), "no tool was added for it: nothing is paid when none fits")

    def test_every_kind_of_ai_gets_what_suits_it(self):
        agent, turn, session = self.compose(self.ESSAY, ("api", "groq", "x"), lean=True)
        self.assertIn("Answer the strongest objection", agent._compose(turn, session, False))
        for service in ("own", "ollama", "lmstudio"):
            session.spec, session.books, turn.advice = ("api", service, "x"), set(), None
            sent = agent._compose(turn, session, False)
            self.assertIn("one clear claim", sent, service)
            self.assertNotIn("Answer the strongest objection", sent, "a small AI on this computer gets the brief one")
        session.spec, session.engine, session.earlier = ("api", "chatgpt", "x"), "codex", ""
        for _ in range(2):
            turn.advice = None      # (the next request)
            self.assertIn("Answer the strongest objection", agent._compose(turn, session, False), "ChatGPT begins afresh each time")

    def test_a_message_written_twice_for_the_same_brain_keeps_it(self):
        agent, turn, session = self.compose(self.ESSAY)
        for _ in range(2):
            self.assertIn("Answer the strongest objection", agent._compose(turn, session, False), "it has not answered yet, so it has not heard it")
        turn.advice = None          # (the next request of the same kind)
        self.assertNotIn("Answer the strongest objection", agent._compose(turn, session, False))

    def test_not_for_overheard_talk_nor_a_service_that_only_searches(self):
        agent, turn, session = self.compose(self.ESSAY, heard=True)
        self.assertNotIn("disagree with", agent._compose(turn, session, False))
        turn.heard, session.plain = False, True
        self.assertNotIn("disagree with", agent._compose(turn, session, False))


class TestMakingASkill(unittest.TestCase):
    def test_asked_for_in_everyday_words(self):
        for text in ("make a skill from this document", "Turn this chat into a skill", "can you turn what we just did into a skill? I want to turn this into a skill",
                     "create a skill out of the attached pdf", "save this as a skill", "make me a skill based on this", "turn our conversation into a slash command"):
            self.assertEqual(playbooks.pick(text)[:1], ["make-a-skill"], text)

    def test_not_for_other_talk_of_skills(self):
        for text in ("what skills do I need for this job?", "write a cover letter that turns this into a strength", "make a Claude skill from this repo",
                     "turn this into a table", "improve my cooking skill", "add a skill to my resume from this list", "how do I get better at the skill of drawing"):
            self.assertNotIn("make-a-skill", playbooks.pick(text), text)

    def test_every_part_shows_the_block_the_window_draws(self):
        for part in playbooks._parts("make-a-skill"):
            self.assertIn("```skill\nname: ", part)
            self.assertIn("$ARGUMENTS", part)


class TestInACodingJob(AskingJob):
    def told(self, task):
        self.spec["task"] = task
        self.run_it("ok")
        return (self.work / "TASK.md").read_text("utf-8")

    def test_a_real_job_is_offered_the_one_that_fits(self):
        told = self.told("the total is wrong when the list is empty, find the bug")
        self.assertIn("JARVIS's own playbooks", told)
        self.assertIn("finding-bugs.md", told)
        self.assertTrue((self.work / "playbooks" / "jarvis" / "finding-bugs.md").is_file())

    def test_a_skills_library_that_cannot_be_read_does_not_take_them_along(self):
        with mock.patch("jcc.skills.pick", side_effect=OSError("no library")):
            self.assertIn("finding-bugs.md", self.told("the total is wrong when the list is empty, find the bug"))

    def test_a_small_job_is_told_nothing(self):
        self.assertNotIn("playbook", self.told("rename the variable x to count").lower())


if __name__ == "__main__":
    unittest.main()
