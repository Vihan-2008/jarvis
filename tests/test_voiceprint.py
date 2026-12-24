"""Answer only my voice (jcc/voiceprint.py): what is kept, who gets it, and that it only ever takes away."""
from __future__ import annotations

import io
import json
import math
import time
import unittest
import wave
from unittest import mock

from jcc import config, speech, voiceprint, wake
from tests.helpers import EngineTestCase
from tests.test_gui import GuiTestCase
from tests.test_wake import FakeListener, FakeRecorder, hit

PRINT = [math.sin(i) for i in range(voiceprint.SIZE)]


class TestKept(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.cfg = config.load()

    def test_a_voice_print_is_kept_read_and_deleted(self):
        self.assertEqual((voiceprint.read(self.cfg), voiceprint.status(self.cfg)["learned"]), (None, ""))
        self.assertEqual(voiceprint.save(self.cfg, PRINT)["learned"], time.strftime("%Y-%m-%d"))
        self.assertAlmostEqual(sum(v * v for v in voiceprint.read(self.cfg)), 1, places=2)
        voiceprint.forget(self.cfg)
        self.assertEqual((voiceprint.read(self.cfg), (self.cfg.state_dir / voiceprint.FILE).exists()), (None, False))

    def test_what_is_no_voice_print_is_refused(self):
        for wrong in (None, [], [0.0] * voiceprint.SIZE, PRINT[:-1], [*PRINT[:-1], "1"], [*PRINT[:-1], float("nan")], [*PRINT[:-1], True]):
            with self.assertRaises(ValueError):
                voiceprint.save(self.cfg, wrong)
        self.cfg.state_dir.mkdir(parents=True, exist_ok=True)
        (self.cfg.state_dir / voiceprint.FILE).write_text(json.dumps({"model": "another", "print": PRINT}), "utf-8")
        self.assertIsNone(voiceprint.read(self.cfg), "made with another model")

    def test_with_too_few_words_nobody_is_someone_else(self):
        self.assertFalse(voiceprint.someone_else(-1, voiceprint.LEVELS[0][0] - 0.1))
        self.assertTrue(voiceprint.someone_else(-0.5, 3))
        self.assertFalse(voiceprint.someone_else(0.9, 3))
        self.assertEqual(sorted(voiceprint.LEVELS), list(voiceprint.LEVELS), "the longer it was, the more is asked")

    def test_it_is_off_at_first_and_does_nothing_without_a_voice_print(self):
        self.assertIs(speech.settings(self.cfg)["my_voice"], False)
        judge = voiceprint.Judge(self.cfg)
        speech.configure(self.cfg, {"my_voice": True})
        self.assertFalse(judge.wanted())
        voiceprint.save(self.cfg, PRINT)
        self.assertTrue(judge.wanted())
        with mock.patch.object(judge, "_load", side_effect=ValueError("not here yet")):
            answer = judge.begin(b"\x01\x02" * 16000)
            end = time.time() + 5
            while not judge.problem_at and time.time() < end:
                time.sleep(0.01)
        self.assertEqual(answer, {"else": False}, "without its model everyone is answered")

    def test_the_sound_is_prepared_as_the_model_expects_it(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("numpy is not installed here")
        sound = [((i * 7919) % 2001 - 1000) + math.floor((i % 1600) * 3 * math.sin(i * i * 0.00002) + 0.5) for i in range(8000)]
        made = voiceprint.features(np, sound)
        self.assertEqual(made.shape, (48, 80))
        for frame, band, want in ((0, 0, 2.592), (0, 40, -0.418), (7, 3, 8.071), (20, 79, -0.101), (33, 11, -2.713), (47, 60, 0.066), (47, 20, -0.238)):
            self.assertAlmostEqual(float(made[frame, band]), want, delta=0.002)       # (Kaldi's own numbers; the window's: tests/whose_voice.test.js)


class TestAfterTheName(EngineTestCase):
    """"Hey JARVIS" with no conversation open: the tray helper takes the request (jcc/wake.py)."""

    def ears(self, whose, *replies):
        self.delivered, self.apart, self.controlled, replies = [], [], [], list(replies)
        FakeRecorder.said = True
        ears = wake.Ears(config.load(), self.delivered.append, None, FakeListener, FakeRecorder, lambda sound: replies.pop(0),
                         control=self.controlled.append, apart=lambda: self.apart.append(1))
        ears.judge = mock.Mock(begin=mock.Mock(return_value={"else": whose}), begin_wav=mock.Mock(return_value={"else": False}))
        return ears

    def test_a_request_in_someone_elses_voice_is_left_and_the_window_is_told(self):
        self.ears(True, "Hey Jarvis.", "open the calculator")._heard(hit("hey jarvis", grammar="wake"))
        self.assertEqual((self.delivered, self.apart), ([], [1]))
        self.ears(False, "Hey Jarvis.", "open the calculator")._heard(hit("hey jarvis", grammar="wake"))
        self.assertEqual((self.delivered, self.apart), (["open the calculator"], []))

    def test_a_request_in_the_same_breath_as_the_name_is_judged_too(self):
        for first, more, passed in ((True, None, False), (False, None, True), (True, True, False), (True, False, True)):
            ears = self.ears(bool(more), "Hey Jarvis, play some music", "by Asha")
            FakeRecorder.said = more is not None
            ears.judge.begin_wav.return_value = {"else": first}
            ears._heard(hit("hey jarvis play some music"))
            self.assertEqual((bool(self.delivered), bool(self.apart)), (passed, not passed), (first, more))

    def test_only_a_recording_it_can_read_is_looked_at(self):
        judge, made = voiceprint.Judge(config.load()), io.BytesIO()
        with wave.open(made, "wb") as sound:
            sound.setparams((1, 2, 16000, 0, "NONE", ""))
            sound.writeframes(b"\x01\x02" * 1600)
        with mock.patch.object(judge, "begin", return_value={"else": True}) as begin:
            self.assertEqual((judge.begin_wav(b"RIFFfake"), judge.begin_wav(None)), ({"else": False},) * 2)
            self.assertEqual(judge.begin_wav(made.getvalue()), {"else": True})
        begin.assert_called_once_with(b"\x01\x02" * 1600)

    def test_anyone_can_stop_it(self):
        self.ears(True, "Hey Jarvis.", "stop")._heard(hit("hey jarvis", grammar="wake"))
        self.assertEqual((self.controlled, self.apart), (["rest"], []))


class TestApi(GuiTestCase):
    def post(self, **body):
        return self.req("POST", "/api/speech", body)

    def test_only_this_computers_own_window_gets_it_and_delete_switches_it_off(self):
        self.assertEqual(self.post(action="voice-print")[1]["print"], None)
        self.assertEqual(self.post(action="voice-learned", print=[1, 2])[0], 400)
        self.assertTrue(self.post(action="voice-learned", print=PRINT)[1]["me"]["learned"])
        self.post(action="settings", settings={"my_voice": True})
        status, shown = self.req("GET", "/api/speech")
        self.assertEqual((status, shown["settings"]["my_voice"], bool(shown["me"]["learned"])), (200, True, True))
        self.assertNotIn("print", shown["me"], "what the settings show never holds the voice print")
        got = self.post(action="voice-print")[1]
        self.assertEqual((len(got["print"]), [tuple(level) for level in got["levels"]]), (voiceprint.SIZE, list(voiceprint.LEVELS)))
        self.assertIn(self.req("POST", "/api/speech", {"action": "voice-print"}, token=False)[0], (401, 403))
        self.assertEqual(self.req("GET", "/voice-models/" + voiceprint.FILE)[0], 404)
        after = self.post(action="voice-forget")[1]
        self.assertEqual((after["settings"]["my_voice"], after["me"]["learned"]), (False, ""))
        self.assertIsNone(voiceprint.read(self.state.cfg))


if __name__ == "__main__":
    unittest.main()
