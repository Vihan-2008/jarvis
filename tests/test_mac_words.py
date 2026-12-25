"""What JARVIS says and knows on a Mac where it was written for Windows: its own words, PDF pages, the battery, the country."""
import base64
import json
import re
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from jcc import doc_inputs, governor, speech, system, watch

STATIC = Path(system.__file__).parent / "static"


def answers(out, code=0):
    return lambda argv, **kw: subprocess.CompletedProcess(argv, code, out, "")


class TestItsOwnWords(unittest.TestCase):
    def mac(self, text):
        with mock.patch.object(system, "PLATFORM", "darwin"):
            return system.words(text)

    def test_windows_and_linux_read_it_as_written(self):
        for platform in ("win32", "linux"):
            with mock.patch.object(system, "PLATFORM", platform):
                self.assertEqual(system.words("Ctrl+K on this PC"), "Ctrl+K on this PC")

    def test_shortcuts(self):
        for windows, mac in (("Ctrl+K", "Cmd+K"), ("Ctrl + Shift + O", "Cmd + Shift + O"), ("Ctrl+`", "Control+`"), ("Ctrl+Space", "Control+Space"),
                             ("Ctrl+Alt+J", "Control+Option+J"), ("Ctrl+Alt+Backspace", "Control+Option+Delete"), ("Ctrl+Alt+Space", "Control+Option+T")):
            self.assertEqual(self.mac(windows), mac)

    def test_no_windows_words_are_left_in_what_a_page_shows_on_a_mac(self):
        # (each of these is chosen by the page itself, or says "Windows and on a Mac")
        fine = re.compile(r"Mac|MAC \? |/\* |navigator\.platform|Windows’? ?own default is|same name Windows")
        for path in [*STATIC.glob("*.js"), *STATIC.glob("*.html")]:
            for number, line in enumerate(self.mac(path.read_text("utf-8")).splitlines(), 1):
                if line.strip().startswith(("//", "/*", "*")) or fine.search(line):
                    continue
                line = re.sub(r"\s//\s.*$", "", line)
                found = re.search(r".{0,40}(\bPC\b|\bWindows\b|Ctrl *\+|PowerShell|Win\+H).{0,40}", line)
                self.assertIsNone(found, f"{path.name}:{number}: {found and found.group(0)}")

    def test_code_is_left_alone(self):
        for path in STATIC.glob("*.js"):
            before, after = path.read_text("utf-8"), self.mac(path.read_text("utf-8"))
            for quote in "'\"`{}()":
                self.assertEqual(before.count(quote), after.count(quote), f"{path.name}: {quote}")


class TestTheMacsOwnVoice(unittest.TestCase):
    def test_a_sentence_is_written_to_a_file_and_read_back(self):
        asked = []

        def run(argv, **kw):
            asked.append((argv, kw.get("input")))
            if "?" in argv:
                return subprocess.CompletedProcess(argv, 0, "Samantha            en_US    # Hello!\nEddy (French (France)) fr_FR    # Bonjour\n", "")
            with wave.open(argv[argv.index("-o") + 1], "wb") as sound:
                sound.setnchannels(1), sound.setsampwidth(2), sound.setframerate(24000), sound.writeframes(b"\1\0" * 50)
            return subprocess.CompletedProcess(argv, 0, "", "")
        with mock.patch.object(system, "PLATFORM", "darwin"), mock.patch.object(speech.subprocess, "run", run):
            self.assertEqual(speech.mac_speech("-o /x [[volm 1]] hello", 24000, 1.1, "fr"), b"\1\0" * 50)
            self.assertEqual(len(speech.sample_speech("Hello")), 100)
        argv, said = asked[1]
        self.assertEqual(said, "-o /x volm 1 hello", "what is said is never an option or an order to `say`")
        self.assertEqual(argv[argv.index("-v") + 1], "Eddy (French (France))")


class TestPdfPagesOnAMac(unittest.TestCase):
    def test_macos_is_asked_with_one_packed_argument(self):
        asked = []

        def run(argv, **kw):
            asked.append(argv)
            return subprocess.CompletedProcess(argv, 0, base64.b64encode(json.dumps({"ok": True, "count": 1, "pages": []}).encode()).decode() + "\n", "")
        with mock.patch.object(system, "PLATFORM", "darwin"), mock.patch.object(doc_inputs.subprocess, "run", run):
            self.assertEqual(doc_inputs.render(Path("/x/it's here")), {"ok": True, "count": 1, "pages": []})
        self.assertEqual(asked[0][:4], ["osascript", "-l", "JavaScript", str(doc_inputs.MAC_BRIDGE)])
        self.assertEqual(len(asked[0]), 5)
        self.assertEqual(json.loads(base64.b64decode(asked[0][4]))["pages"], doc_inputs.PAGES)
        self.assertTrue(doc_inputs.MAC_BRIDGE.is_file())

    def test_linux_still_has_none(self):
        with mock.patch.object(system, "PLATFORM", "linux"):
            self.assertEqual(doc_inputs.render(Path(tempfile.gettempdir()))["problem"], "no-renderer")


class TestTheBatteryAndTheCountry(unittest.TestCase):
    def power(self, out):
        with mock.patch.object(system, "PLATFORM", "darwin"), mock.patch.object(governor, "_battery", {"at": -1e9, "value": None}), \
                mock.patch.object(governor.subprocess, "run", answers(out)):
            return governor.power()

    def test_power(self):
        self.assertEqual(self.power("Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t85%; discharging; 4:10 remaining present: true\n"),
                         {"on_battery": True, "percent": 85})
        self.assertEqual(self.power("Now drawing from 'AC Power'\n"), {"on_battery": False, "percent": None})
        self.assertEqual(self.power(""), {"on_battery": None, "percent": None})

    def test_country(self):
        for said, country in (("en_IN\n", "IN"), ("en_US@rg=inzzzz\n", "IN"), ("zh-Hans_CN\n", "CN"), ("en\n", "US"), ("", "US")):
            with mock.patch.object(system, "PLATFORM", "darwin"), mock.patch.object(watch.os, "name", "posix"), \
                    mock.patch.object(watch.subprocess, "run", answers(said)):
                self.assertEqual(watch.country(), country, said)


if __name__ == "__main__":
    unittest.main()
