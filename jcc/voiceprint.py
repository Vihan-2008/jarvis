"""Whose voice it was: JARVIS learns its owner's voice, and can then leave alone what someone else, or a television, says.

A filter, not a lock. It only ever takes away: what it is sure somebody else said is not acted on. It never lets anything
through that would otherwise be stopped or asked about, it approves nothing, and it is no proof of who is there. Where it
cannot tell (too few words, no model, an error, the answer not there in time), what was said counts as the owner's.

Everything happens on this computer, with CAM++ (WeSpeaker, trained on VoxCeleb; Apache 2.0; fetched once, see
jcc/voicemodels.py). A voice print is 512 numbers that describe a voice; the sentences it was made from are not kept. It is
in one file in the state folder, goes only to the JARVIS window and the tray helper on this computer, and Delete removes it.

The window listens during a conversation (jcc/static/nova-ears.js), the tray helper takes the request after "Hey JARVIS" when
there is none (jcc/wake.py): both compare in the same way, with the levels below.
"""
from __future__ import annotations

import io
import json
import math
import threading
import time
import wave
from pathlib import Path

from jcc.vault import atomic_write

FILE, MODEL, SIZE = "voice-print.json", "campplus-voxceleb-1", 512
SENTENCES = 5                       # how many sentences the owner says once, to teach it
RATE, MOST = 16000, 4.0             # how much speech is looked at (seconds): more takes longer and tells hardly more
# How alike two voices have to be (1: the same, about 0: nothing in common) to count as the owner's, by how many seconds of
# speech there were. Below the shortest, nothing is decided. Measured with 40 voices, see docs/GUIDE.md.
LEVELS = ((0.8, 0.12), (1.5, 0.17), (2.5, 0.20))


def _path(cfg) -> Path:
    return Path(cfg.state_dir) / FILE


def read(cfg) -> list[float] | None:
    """The owner's voice print, or None. One made with another model would mean nothing to this one."""
    try:
        saved = json.loads(_path(cfg).read_text("utf-8"))
        return _checked(saved["print"]) if saved.get("model") == MODEL else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def _checked(values) -> list[float]:
    if not isinstance(values, list) or len(values) != SIZE or not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in values):
        raise ValueError("That is not a voice print.")
    length = math.sqrt(sum(v * v for v in values))
    if length < 1e-6:
        raise ValueError("That is not a voice print.")
    return [round(v / length, 5) for v in values]


def save(cfg, values) -> dict:
    made = _checked(values)
    Path(cfg.state_dir).mkdir(parents=True, exist_ok=True)
    atomic_write(_path(cfg), json.dumps({"model": MODEL, "learned": time.strftime("%Y-%m-%d"), "print": made}))
    return status(cfg)


def forget(cfg) -> dict:
    _path(cfg).unlink(missing_ok=True)
    return status(cfg)


def status(cfg) -> dict:
    """What the settings show. Never the voice print itself."""
    learned = ""
    if read(cfg):
        try:
            learned = str(json.loads(_path(cfg).read_text("utf-8")).get("learned", ""))[:10] or "yes"
        except (OSError, ValueError):
            pass
    return {"learned": learned, "sentences": SENTENCES}


def someone_else(alike: float, seconds: float) -> bool:
    """Only when it is plain: with too few words it is never said."""
    level = None
    for least, wanted in LEVELS:
        if seconds >= least:
            level = wanted
    return level is not None and alike < level


# ------------------------------------------------------------------ comparing, in the tray helper
def _bands(np):
    """80 bands from 20 Hz to 8 kHz, evenly spaced as the ear hears them (Kaldi's, which the model was taught with)."""
    mel = lambda f: 1127 * np.log(1 + f / 700)                                                # noqa: E731
    low, step, at = mel(20.0), (mel(8000.0) - mel(20.0)) / 81, mel(np.arange(257) * RATE / 512)
    bands = np.zeros((257, 80), np.float32)
    for i in range(80):
        a, b, c = low + i * step, low + (i + 1) * step, low + (i + 2) * step
        bands[:, i] = np.maximum(0, np.minimum((at - a) / (b - a), (c - at) / (c - b)))
    bands[256] = 0
    return bands


def features(np, sound, bands=None):
    """sound: samples as 16-bit numbers. 25 ms every 10 ms, 80 bands, each band's average taken off."""
    bands = _bands(np) if bands is None else bands
    frames = np.lib.stride_tricks.sliding_window_view(np.asarray(sound, np.float32), 400)[::160]
    frames = frames - frames.mean(1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * 0.03, frames[:, 1:] - 0.97 * frames[:, :-1]], 1) * (0.54 - 0.46 * np.cos(2 * np.pi * np.arange(400) / 399))
    logs = np.log(np.maximum((np.abs(np.fft.rfft(frames, 512)) ** 2) @ bands, 1.1920929e-07))
    return (logs - logs.mean(0)).astype(np.float32)


class Judge:
    """Tells the owner's voice from another's, off to the side, while the words are being written down. Used by jcc/wake.py."""

    def __init__(self, cfg):
        self.cfg, self.lock, self.models, self.problem_at = cfg, threading.Lock(), None, 0.0

    def wanted(self) -> bool:
        from jcc import speech
        return speech.settings(self.cfg).get("my_voice") is True and _path(self.cfg).is_file()

    def _load(self):
        import numpy
        import onnxruntime

        from jcc import voicemodels
        names = ("campplus.onnx", "silero_vad.onnx")
        if not all(voicemodels.present(self.cfg, name) for name in names):
            raise ValueError("not here yet")
        options = onnxruntime.SessionOptions()
        options.inter_op_num_threads = options.intra_op_num_threads = 1
        options.log_severity_level = 3
        made = [onnxruntime.InferenceSession(str(voicemodels.folder(self.cfg) / name), sess_options=options, providers=["CPUExecutionProvider"]) for name in names]
        self.models = (numpy, _bands(numpy), *made)

    def _speech(self, np, listen, sound):
        """Only the parts in which someone speaks, up to MOST seconds of them."""
        state, before, kept = np.zeros((2, 1, 128), np.float32), np.zeros(64, np.float32), []
        for at in range(0, len(sound) - 511, 512):
            piece = sound[at:at + 512].astype(np.float32) / 32768
            sure, state = listen.run(None, {"input": np.concatenate([before, piece])[None], "state": state, "sr": np.array(RATE, np.int64)})
            before = piece[-64:]
            if sure[0, 0] >= 0.5:
                kept.append(sound[at:at + 512])
                if len(kept) * 512 >= MOST * RATE:
                    break
        return np.concatenate(kept) if kept else sound[:0]

    def begin_wav(self, wav: bytes) -> dict:
        """The same for a recording with a header, as Windows' own listener hands them over."""
        try:
            with wave.open(io.BytesIO(wav), "rb") as sound:
                if (sound.getframerate(), sound.getnchannels(), sound.getsampwidth()) == (RATE, 1, 2):
                    return self.begin(sound.readframes(sound.getnframes()))
        except (wave.Error, EOFError, TypeError):
            pass
        return {"else": False}

    def begin(self, sound: bytes) -> dict:
        """Start looking at what was said so far. The answer turns up in the dict, and nobody waits for it."""
        answer = {"else": False}
        if not self.wanted() or time.time() < self.problem_at + 60:
            return answer

        def work():
            try:
                with self.lock:
                    mine = read(self.cfg)
                    if not mine:
                        return
                    if not self.models:
                        self._load()
                    np, bands, whose, listen = self.models
                    words = self._speech(np, listen, np.frombuffer(sound, np.int16))
                    seconds = len(words) / RATE
                    if seconds < LEVELS[0][0]:
                        return
                    out = whose.run(None, {whose.get_inputs()[0].name: features(np, words, bands)[None]})[0][0]
                    alike = float(out @ np.array(mine, np.float32) / (np.linalg.norm(out) or 1))
                answer["else"] = someone_else(alike, seconds)
            except Exception:  # noqa: BLE001 - whatever goes wrong, what was said counts as the owner's
                self.problem_at = time.time()
        threading.Thread(target=work, daemon=True, name="whose-voice").start()
        return answer
