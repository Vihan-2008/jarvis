"""JARVIS's own voice (jcc/ownvoice.py), with a stand-in for its engine. Nothing is downloaded, started or heard."""
import array
import hashlib
import io
import json
import math
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from jcc import ownvoice, speech, voicemodels
from tests.helpers import EngineTestCase

SOUND = array.array("h", (int(8000 * math.sin(2 * math.pi * 120 * i / 24000)) for i in range(48000))).tobytes()      # two seconds of a low hum


class Engine:
    """What the engine program answers, on a real port of this computer."""

    def __init__(self, slow=0.0, broken=False):
        self.said, engine = [], self
        self.slow, self.broken, self.ended = slow, broken, False

        class Answers(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()

            def do_POST(self):
                engine.said.append(self.rfile.read(int(self.headers["Content-Length"])).decode())
                self.send_response(500 if engine.broken else 200)
                self.end_headers()
                if not engine.broken:
                    time.sleep(engine.slow)
                    self.wfile.write(b"RIFF" + bytes(40) + SOUND)

            def log_message(self, *args):
                pass
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Answers)
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()

    pid = 4242

    def poll(self):
        return 0 if self.ended else None

    def kill(self):
        self.ended = True

    def wait(self, timeout=None):
        return 0

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class OwnVoiceCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = self.make_engine().cfg
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as box:
            box.writestr("pocket-tts-3.3.0/pocket-tts.exe", b"program")
        data = {"pocket-tts-windows.zip": packed.getvalue(), "speak-large-model.safetensors": b"L", "speak-large-tokenizer.json": b"T",
                "speak-small-model.safetensors": b"S", "speak-small-tokenizer.model": b"t"}
        files = {n: ("https://example.invalid/" + n, len(d), hashlib.sha256(d).hexdigest()) for n, d in data.items()}
        packs = {"speak-large": tuple(data)[:3], "speak-small": ("pocket-tts-windows.zip", *tuple(data)[3:])}
        for patch in (mock.patch.dict(voicemodels.FILES, files), mock.patch.dict(voicemodels.PACKS, packs), mock.patch.object(ownvoice, "machine", lambda: "windows"),
                      mock.patch.object(ownvoice.os, "cpu_count", lambda: 8), mock.patch.object(ownvoice, "_memory", lambda free=False: 16_000_000_000),
                      mock.patch.object(ownvoice.system, "kill_tree")):
            patch.start()
            self.addCleanup(patch.stop)
        self.data = data
        self.voice = ownvoice.OwnVoice(self.cfg)
        self.addCleanup(self.voice.close)

    def put(self, *names):
        place = voicemodels.folder(self.cfg)
        place.mkdir(parents=True, exist_ok=True)
        for name in names or self.data:
            (place / name).write_bytes(self.data[name])

    def stand_in(self, **how):
        engine = Engine(**how)
        self.addCleanup(engine.close)
        started = []

        def start(command, **options):
            started.append((command, options))
            self.voice.port = engine.server.server_address[1]
            engine.ended = False
            return engine
        patch = mock.patch.object(ownvoice.subprocess, "Popen", start)
        patch.start()
        self.addCleanup(patch.stop)
        engine.started = started
        return engine


class Speaking(OwnVoiceCase):
    def test_a_sentence_is_made_on_this_computer_and_the_engine_stays_for_the_next(self):
        self.put()
        engine = self.stand_in()
        self.assertEqual(b"".join(self.voice.say("Good morning.")), SOUND)
        self.assertEqual(b"".join(self.voice.say("Caf\u00e9 \U0001F44D"))[:10], SOUND[:10])
        self.assertEqual(engine.said, ["text=Good+morning.", "text=Caf%C3%A9"])
        self.assertEqual(len(engine.started), 1)
        command, options = engine.started[0]
        self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")
        self.assertTrue(command[command.index("--default-voice") + 1].endswith("jarvis.safetensors"))
        self.assertEqual(Path(command[0]).read_bytes(), b"program")
        self.assertIn("tokenizer: tokenizers", Path(command[command.index("--config") + 1]).read_text("utf-8"))

    def test_what_it_cannot_read_is_refused_before_any_sound(self):
        self.put()
        engine = self.stand_in()
        for text in ("\u0928\u092e\u0938\u094d\u0924\u0947", "\u041f\u0440\u0438\u0432\u0435\u0442", "\U0001F44D", "  "):
            with self.assertRaises(ownvoice.CannotSay):
                self.voice.say(text)
        self.assertEqual(engine.said, [])

    def test_without_its_files_or_with_a_broken_engine_it_says_so_at_once(self):
        with self.assertRaises(ownvoice.CannotSay):
            self.voice.say("Hello.")
        self.put()
        self.stand_in(broken=True)
        with self.assertRaises(ownvoice.CannotSay):
            self.voice.say("Hello.")

    def test_an_engine_that_stops_halfway_is_started_again_and_the_sentence_is_finished(self):
        self.put()
        engine, made, times = self.stand_in(), self.voice._made, []

        def stops(text):
            times.append(text)
            if len(times) == 1:
                yield SOUND[:1000]
                raise ownvoice.CannotSay("the engine stopped")
            engine.killed = 1 if self.voice.proc is None else 0
            yield from made(text)
        with mock.patch.object(self.voice, "_made", stops):
            self.assertEqual(b"".join(self.voice.say("Good morning.")), SOUND, "nothing is missing and nothing is said twice")
        self.assertEqual(len(engine.started), 1)
        self.assertEqual((engine.killed, len(times)), (1, 2), "with a fresh engine")

    def test_a_stop_is_noted_with_its_cause_and_without_what_was_said(self):
        self.put()
        engine = self.stand_in()
        self.voice.warm()
        engine.close()                                      # (nothing answers any more)
        engine.wait = lambda timeout=None: -1073741819
        engine.ended = False
        kept = self.cfg.state_dir / "voice-engine-stops.json"
        kept.write_text(json.dumps([{"at": n} for n in range(20)]), "utf-8")
        with self.assertRaises(ownvoice.CannotSay):
            self.voice.say("My secret plan.")
        text = kept.read_text("utf-8")
        rows = json.loads(text)
        self.assertEqual(len(rows), 20)
        self.assertEqual((rows[-1]["engine"], rows[-1]["size"], rows[-1]["free_memory_mb"]), ("ended with 0xc0000005", "large", 16000))
        self.assertNotIn("secret", text)

    def test_a_sentence_cut_off_leaves_the_way_free_for_the_next(self):
        self.put()
        self.stand_in()
        sound = self.voice.say("A long one.")
        next(sound)
        sound.close()
        self.assertFalse(self.voice.turn.locked())
        self.assertEqual(b"".join(self.voice.say("Next.")), SOUND)

    def test_it_is_closed_after_a_while_without_a_word(self):
        self.put()
        engine = self.stand_in()
        list(self.voice.say("Hello."))
        self.voice.idle_check()
        self.assertFalse(engine.ended)
        self.voice.used -= ownvoice.QUIET + 1
        self.voice.idle_check()
        self.assertTrue(engine.ended)

    def test_somebody_beginning_to_speak_keeps_it_from_being_closed(self):
        self.put()
        engine = self.stand_in()
        list(self.voice.say("Hello."))
        self.voice.used -= ownvoice.QUIET + 1
        self.voice.warm()
        self.voice.idle_check()
        self.assertFalse(engine.ended)

    def test_faster_and_slower_change_the_length_and_not_the_pitch(self):
        def crossings(sound):
            samples = array.array("h", sound)
            return sum(1 for a, b in zip(samples, samples[1:]) if a < 0 <= b) / (len(samples) / 24000)
        for speed in (0.85, 1.2):
            made = b"".join(ownvoice.paced(iter([SOUND[i:i + 5001] for i in range(0, len(SOUND), 5001)]), speed))
            self.assertAlmostEqual(len(made) / len(SOUND), 1 / speed, delta=0.05)
            self.assertAlmostEqual(crossings(made), 120, delta=6)
        self.assertEqual(b"".join(ownvoice.paced(iter([SOUND]), 1.0)), SOUND)


class Sizes(OwnVoiceCase):
    def test_a_smaller_computer_gets_the_smaller_engine(self):
        self.assertEqual(self.voice.pack(), "speak-large")
        with mock.patch.object(ownvoice.os, "cpu_count", lambda: 4):
            self.assertEqual(self.voice.pack(), "speak-small")
        with mock.patch.object(ownvoice, "_memory", lambda: 4_000_000_000):
            self.assertEqual(self.voice.pack(), "speak-small")
        with mock.patch.object(ownvoice, "machine", lambda: ""):
            self.assertEqual((self.voice.pack(), self.voice.status()["available"], self.voice.ready()), ("", False, False))

    def test_a_computer_that_cannot_keep_up_changes_to_the_smaller_engine_by_itself(self):
        self.put()
        self.stand_in()
        self.voice.running_size = "large"
        self.voice._judge(2.0, 1.9)
        self.voice._judge(2.0, 0.5)                                 # one slow sentence is not enough
        for _ in range(3):
            self.assertEqual(self.voice.size(), "large")
            self.voice._judge(2.0, 1.9)
        self.assertEqual(self.voice.size(), "small")

    def test_the_download_is_checked_and_nothing_wrong_is_kept(self):
        seen = threading.Event()

        def wrong(url):
            seen.set()
            return b"?"
        voicemodels.fetch(self.cfg, "speak-small", get=wrong)
        self.assertTrue(seen.wait(5))
        end = time.time() + 5
        while time.time() < end and not (self.voice.status()["fetching"] or voicemodels._fetching["speak-small"]).get("error"):
            time.sleep(0.01)
        self.assertIn("own voice", voicemodels._fetching.pop("speak-small")["error"])
        self.assertEqual([p.name for p in voicemodels.folder(self.cfg).iterdir()], [])
        voicemodels.fetch(self.cfg, "speak-small", get=lambda url: self.data[url.rsplit("/", 1)[-1]])
        end = time.time() + 5
        while time.time() < end and "speak-small" in voicemodels._fetching:
            time.sleep(0.01)
        with mock.patch.object(ownvoice.os, "cpu_count", lambda: 2):
            self.assertTrue(self.voice.ready())

    def test_asking_again_while_it_is_coming_or_already_here_gets_an_answer(self):
        go = threading.Event()
        self.addCleanup(go.set)
        voicemodels.fetch(self.cfg, "speak-small", get=lambda url: go.wait(10) and self.data[url.rsplit("/", 1)[-1]])
        asked = threading.Thread(target=voicemodels.fetch, args=(self.cfg, "speak-small"), daemon=True)
        asked.start()
        asked.join(5)
        self.assertFalse(asked.is_alive())
        go.set()
        end = time.time() + 5
        while time.time() < end and "speak-small" in voicemodels._fetching:
            time.sleep(0.01)
        self.assertNotIn("speak-small", voicemodels._fetching)

    def test_the_real_list_names_what_each_engine_needs(self):
        for large in ("large", "small"):
            pack = ownvoice.SIZES[large]
            self.assertTrue((ownvoice.VOICES / pack[1]).is_file())
            text = ownvoice.recipe(large, Path("C:/it's here/m"), Path("t"))
            self.assertIn("'C:/it''s here/m'", text)
            self.assertNotIn("@TABLE@", text)
            self.assertNotIn("\r", text)


class Choosing(OwnVoiceCase):
    def test_the_choice_is_kept_and_an_elevenlabs_key_still_comes_first(self):
        self.assertEqual(speech.engines(self.cfg)[1], "browser")
        with mock.patch.object(speech, "key", lambda: "k" * 30):
            self.assertEqual(speech.engines(self.cfg)[1], "eleven")
            speech.configure(self.cfg, {"speak": "jarvis"})
            self.assertEqual((speech.engines(self.cfg)[1], speech.settings(self.cfg)["speak"]), ("browser", "jarvis"))


if __name__ == "__main__":
    unittest.main()
