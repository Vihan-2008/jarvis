"""JARVIS's own voice, made on this computer: free, without a key, and nothing it says is sent anywhere.

The voice is original. It is a blend of three openly licensed voices (jcc/voice/README.md), so it is no real person's.
The engine is Kyutai's Pocket TTS (code MIT, model CC BY 4.0), a small program without Python. It comes in two sizes:
the larger one sounds more natural, and the smaller one is for computers that could not keep up with it. The program and the
model are not in the installer: they are fetched once, at fixed versions, and kept only if they are the known files
(jcc/voicemodels.py). The voice itself is in jcc/voice.

The program runs hidden, answers on this computer only, and is closed after a few minutes without a word. It speaks
English. Whenever it cannot speak (not fetched yet, another script, too slow, stopped working) the window uses the voice
it used before.
"""
from __future__ import annotations

import array
import ctypes
import http.client
import json
import os
import platform
import socket
import subprocess
import tarfile
import threading
import time
import unicodedata
import urllib.parse
import zipfile
from pathlib import Path

from jcc import system, voicemodels

RATE = 24000                # what the engine makes, and what the window plays (speech.PCM_RATE)
QUIET = 300.0               # seconds without a word, after which the engine is closed
MOST = 3000                 # letters in one sentence (longer is cut)
HEADER = 44                 # the WAV header before the sound
VOICES = Path(__file__).with_name("voice")
SIZES = {"large": ("speak-large", "jarvis.safetensors"), "small": ("speak-small", "jarvis-small.safetensors")}


class CannotSay(ValueError):
    """This voice cannot say it (or not now). The window then uses the voice it used before."""


# ---------------------------------------------------------------------- can this computer do it
def _fast_instructions() -> bool:
    """AVX2, which the engine needs on Intel and AMD processors (nearly all since 2013)."""
    try:
        if os.name == "nt":
            return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(40))
        told = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.optional.avx2_0"], capture_output=True, text=True, timeout=5).stdout
        return told.strip() == "1"
    except (OSError, AttributeError, subprocess.SubprocessError):
        return False


def machine() -> str:
    """Which engine program fits: "windows", "mac-arm", "mac-intel", or "" where there is none."""
    chip = platform.machine().lower()
    if system.kind() == "windows" and chip in ("amd64", "x86_64"):
        return "windows" if _fast_instructions() else ""
    if system.kind() == "mac":
        if chip == "arm64":
            return "mac-arm"
        return "mac-intel" if _fast_instructions() else ""
    return ""


def _memory(free: bool = False) -> int:
    """This computer's memory in bytes, or what is free of it (0: not known)."""
    try:
        if os.name == "nt":
            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in "abcdefg"]
            now = Status()
            now.length = ctypes.sizeof(now)
            return int(now.b if free else now.a) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(now)) else 0
        return os.sysconf("SC_PAGE_SIZE") * (0 if free else os.sysconf("SC_PHYS_PAGES"))
    except (OSError, ValueError, AttributeError):
        return 0


# ---------------------------------------------------------------------- the words and the sound
def sayable(text: str) -> str:
    """`text` as this voice can say it. Raises CannotSay for writing it does not know, such as Hindi or Russian."""
    text = "".join(c if unicodedata.category(c) not in ("So", "Cf", "Cn", "Co", "Cs") else " " for c in str(text))
    text = " ".join(text.split())[:MOST]
    letters = [c for c in text if c.isalpha()]
    if any(not unicodedata.name(c, "").startswith(("LATIN", "FEMININE", "MASCULINE", "MICRO", "GREEK")) for c in letters):
        raise CannotSay("another script")
    if not any(c.isalnum() for c in text):
        raise CannotSay("nothing to say")
    return text


def paced(pieces, speed: float):
    """The same sound faster or slower without changing its pitch (overlapping short stretches where they match best).

    pieces: raw 16-bit mono sound as it is made. Gives the same, a little later."""
    if abs(speed - 1.0) < 0.02:
        yield from pieces
        return
    step, most = RATE // 50, RATE // 125                                 # 20 ms at a time, looking 8 ms either way
    ahead = step * speed
    fade = [i / step for i in range(step)]
    sound, at, tail, dropped = array.array("h"), 0.0, None, 0

    def stretches(ending: bool):
        nonlocal at, tail, dropped
        while True:
            start = int(at) - dropped
            if start + most + 2 * step > len(sound):
                break
            best = start
            if tail is not None:
                want = tail[::6]
                best = max(range(max(0, start - most), start + most + 1, 6),
                           key=lambda where: sum(a * b for a, b in zip(want, sound[where:where + step:6])))
                out = array.array("h", (int(tail[i] * (1 - fade[i]) + sound[best + i] * fade[i]) for i in range(step)))
            else:
                out = sound[best:best + step]
            tail = sound[best + step:best + 2 * step]
            at += ahead
            yield out.tobytes()
            behind = int(at) - dropped - most
            if behind > RATE:
                del sound[:behind]
                dropped += behind
        if ending and tail is not None:
            yield tail.tobytes()

    rest = b""
    for piece in pieces:
        piece = rest + piece
        whole = len(piece) // 2 * 2
        rest = piece[whole:]
        sound.frombytes(piece[:whole])
        yield from stretches(False)
    sound.frombytes(bytes(2 * (most + 2 * step)))
    yield from stretches(True)


# ---------------------------------------------------------------------- the engine
def recipe(size: str, model: Path, words: Path) -> str:
    """The engine's description of a model (Kyutai's own for these two, with the files' places on this computer)."""
    large = size == "large"
    file, table = str(model).replace("\\", "/").replace("'", "''"), str(words).replace("\\", "/").replace("'", "''")
    return "\n".join([
        f"weights_path: '{file}'", f"weights_path_without_voice_cloning: '{file}'",
        "default_temperature: 0.3",                                     # (what listeners preferred, by its makers' tests)
        "replace_characters:", "  '\u2019': \"'\"", "  '\u2018': \"'\"",
        *(["  '\u201c': '\"'", "  '\u201d': '\"'"] if large else ["  '\u2013': ','", "  '\u2014': ','"]),
        *(LARGE if large else SMALL).replace("@TABLE@", f"'{table}'").strip("\n").split("\n"), ""])


# (The shapes of the two models, as their makers give them.)
LARGE = """
flow_lm:
  insert_bos_before_voice: true
  dtype: float32
  flow:
    depth: 6
    dim: 512
  transformer:
    d_model: 1024
    hidden_scale: 4
    max_period: 10000
    num_heads: 16
    num_layers: 6
  lookup_table:
    dim: 1024
    n_bins: 4000
    tokenizer: tokenizers
    tokenizer_path: @TABLE@
mimi:
  dtype: float32
  sample_rate: 24000
  inner_dim: 32
  outer_dim: 512
  channels: 1
  frame_rate: 12.5
  seanet:
    dimension: 512
    channels: 1
    n_filters: 64
    n_residual_layers: 1
    ratios:
    - 6
    - 5
    - 4
    kernel_size: 7
    residual_kernel_size: 3
    last_kernel_size: 3
    dilation_base: 2
    pad_mode: constant
    compress: 2
  transformer:
    d_model: 512
    num_heads: 8
    num_layers: 2
    layer_scale: 0.01
    context: 250
    dim_feedforward: 2048
    input_dimension: 512
    output_dimensions:
    - 512
  quantizer:
    dimension: 32
    output_dimension: 512
"""
SMALL = """
flow_lm:
  insert_bos_before_voice: true
  dtype: float32
  flow:
    depth: 4
    dim: 192
    type: drifting
  transformer:
    d_model: 512
    hidden_scale: 1
    max_period: 10000
    num_heads: 8
    num_layers: 8
    attn_dim: null
    num_kv_heads: null
  lookup_table:
    dim: 512
    n_bins: 4000
    tokenizer: sentencepiece
    tokenizer_path: @TABLE@
    rank: null
  z_dim: 64
mimi:
  dtype: float32
  sample_rate: 24000
  inner_dim: 32
  outer_dim: 128
  channels: 1
  frame_rate: 12.5
  seanet:
    dimension: 512
    channels: 1
    n_filters: 64
    n_residual_layers: 1
    ratios:
    - 6
    - 5
    - 4
    kernel_size: 7
    residual_kernel_size: 3
    last_kernel_size: 3
    dilation_base: 2
    pad_mode: constant
    compress: 2
  transformer:
    d_model: 512
    num_heads: 8
    num_layers: 2
    layer_scale: 0.01
    context: 250
    dim_feedforward: 2048
    input_dimension: 512
    output_dimensions:
    - 512
  quantizer:
    dimension: 32
    output_dimension: 128
  decoder_seanet:
    dimension: 128
    channels: 1
    n_filters: 32
    n_residual_layers: 1
    ratios:
    - 6
    - 5
    - 4
    kernel_size: 3
    residual_kernel_size: 3
    last_kernel_size: 3
    dilation_base: 2
    pad_mode: constant
    compress: 2
  decoder_transformer:
    d_model: 128
    num_heads: 4
    num_layers: 12
    layer_scale: 0.01
    context: 50
    dim_feedforward: 384
    input_dimension: 128
    output_dimensions:
    - 128
default_eos_threshold: -1.0
"""


_job = None


def _tie(proc) -> None:
    """Windows ends the engine whenever JARVIS ends, even when JARVIS is stopped hard (an update, removing the app). Elsewhere, or if
    Windows refuses, _end_leftover does it at the next start."""
    global _job
    if os.name != "nt" or not isinstance(getattr(proc, "_handle", None), int):
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes, kernel.CreateJobObjectW.restype = (ctypes.c_void_p, wintypes.LPCWSTR), wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    if _job is None:
        job = kernel.CreateJobObjectW(None, None)
        limits = (ctypes.c_byte * (144 if ctypes.sizeof(ctypes.c_void_p) == 8 else 112))()       # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        ctypes.c_uint32.from_buffer(limits, 16).value = 0x2000                                    # LimitFlags: kill on job close
        if not job or not kernel.SetInformationJobObject(job, 9, limits, len(limits)):
            return
        _job = job                                   # (kept open for as long as JARVIS runs: closing it is what ends the engine)
    kernel.AssignProcessToJobObject(_job, int(proc._handle))


class OwnVoice:
    def __init__(self, cfg):
        self.cfg = cfg
        self.lock = threading.RLock()            # starting and stopping
        self.turn = threading.Lock()             # one sentence at a time: the engine makes one at a time
        self.proc, self.port, self.running_size = None, 0, ""
        self.used, self.failed_at = 0.0, -1e9
        self.late = 0                            # sentences in a row that were made too slowly

    # ---------------------------------------------------------------- what is here
    def size(self) -> str:
        """The size for this computer: the larger one where it can keep up, or "" where there is no engine for it."""
        if not machine():
            return ""
        if (voicemodels.folder(self.cfg) / "speak-slow").exists():       # the larger one was tried here and was too slow
            return "small"
        memory = _memory()
        return "large" if (os.cpu_count() or 1) >= 8 and (not memory or memory > 7_000_000_000) else "small"

    def pack(self) -> str:
        return SIZES[self.size()][0] if self.size() else ""

    def ready(self) -> bool:
        pack = self.pack()
        return bool(pack) and all(voicemodels.present(self.cfg, n) for n in voicemodels.PACKS[pack])

    def status(self) -> dict:
        """What the window needs: can this computer have it, is it here, and is it on its way."""
        pack = self.pack()
        if not pack:
            return {"available": False, "ready": False, "size": 0, "fetching": None}
        found = voicemodels.pack_status(self.cfg, pack)
        return {**found, "pack": pack}

    # ---------------------------------------------------------------- the program
    def running(self) -> bool:
        return bool(self.proc and self.proc.poll() is None)

    def _program(self) -> Path:
        """The engine program, unpacked from its checked archive (once)."""
        archive_name = next(n for n in voicemodels.PACKS[self.pack()] if n.startswith("pocket-tts-"))
        archive = voicemodels.folder(self.cfg) / archive_name
        name = "pocket-tts.exe" if archive_name.endswith(".zip") else "pocket-tts"
        place = voicemodels.folder(self.cfg) / "speak"
        program, mark = place / name, place / "from.txt"
        digest = voicemodels.FILES[archive_name][2]
        try:
            if program.is_file() and mark.read_text("utf-8") == digest:
                return program
        except OSError:
            pass
        place.mkdir(parents=True, exist_ok=True)
        mark.unlink(missing_ok=True)
        if name.endswith(".exe"):
            with zipfile.ZipFile(archive) as box:
                data = box.read(next(n for n in box.namelist() if n.rsplit("/", 1)[-1] == name))
        else:
            with tarfile.open(archive) as box:
                data = box.extractfile(next(m for m in box.getmembers() if m.isfile() and m.name.rsplit("/", 1)[-1] == name)).read()
        partial = place / (name + ".part")
        partial.write_bytes(data)
        partial.chmod(0o755)
        partial.replace(program)
        mark.write_text(digest, "utf-8")
        return program

    def _command(self, size: str, port: int) -> list[str]:
        pack, voice = SIZES[size]
        folder = voicemodels.folder(self.cfg)
        names = voicemodels.PACKS[pack]
        model, table = (folder / next(n for n in names if part in n) for part in ("model", "tokenizer"))
        described = folder / "speak" / f"{size}.yaml"
        program = self._program()
        described.write_text(recipe(size, model, table), "utf-8")
        return [str(program), "serve", "--config", str(described), "--default-voice", str(VOICES / voice), "--host", "127.0.0.1", "--port", str(port), "--quantize"]

    def _end_leftover(self) -> None:
        """If JARVIS was closed abruptly its engine may still be running. End that one only."""
        record = voicemodels.folder(self.cfg) / "speak" / "engine.pid"
        try:
            pid = int(record.read_text("utf-8"))
            record.unlink(missing_ok=True)
            if pid > 0 and system.program_of(pid) == record.with_name("pocket-tts.exe" if os.name == "nt" else "pocket-tts"):
                system.kill_tree(pid)
        except (OSError, ValueError):
            pass

    def open(self) -> bool:
        """Make sure it runs. False where it cannot."""
        with self.lock:
            self.used = time.monotonic()
            size = self.size()
            if self.running() and self.running_size == size:
                return True
            if time.monotonic() - self.failed_at < 60 or not self.ready():
                return False                     # (it could not a moment ago: not tried again for every sentence)
            self.close()
            try:
                self._end_leftover()
                with socket.socket() as probe:
                    probe.bind(("127.0.0.1", 0))
                    self.port = probe.getsockname()[1]
                self.proc = subprocess.Popen(
                    self._command(size, self.port), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=system.no_window(),
                    env={**os.environ, "RAYON_NUM_THREADS": str(max(1, min(4, (os.cpu_count() or 2) // 2))), "HF_HUB_OFFLINE": "1"})
                _tie(self.proc)
                (voicemodels.folder(self.cfg) / "speak" / "engine.pid").write_text(str(self.proc.pid), "utf-8")
                end = time.monotonic() + 20
                while time.monotonic() < end and self.proc.poll() is None:
                    try:
                        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=2)
                        connection.request("GET", "/health")
                        good = connection.getresponse().status == 200
                        connection.close()
                        if good:
                            self.running_size = size
                            return True
                    except (OSError, http.client.HTTPException):
                        time.sleep(0.03)
                raise OSError("the engine did not start")
            except (OSError, ValueError, StopIteration, KeyError, zipfile.BadZipFile, tarfile.TarError):
                self.close()
                self.failed_at = time.monotonic()
                return False

    def warm(self) -> None:
        """Started ahead of the first sentence, and one word made for nobody, so that the first one comes as fast as the rest."""
        if self.running():
            self.used = time.monotonic()         # (it is about to be needed: not closed for being quiet just now)
            return
        if not self.open():
            return
        try:
            for _ in self._made("Hello."):
                pass
        except CannotSay:
            pass

    # ---------------------------------------------------------------- speaking
    def _made(self, text: str):
        """Raw sound from the engine as it is made."""
        with self.turn:
            if not self.open():
                raise CannotSay("the engine is not running")
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
            started, made, waited = time.monotonic(), 0, 0.0
            try:
                try:
                    connection.request("POST", "/tts", urllib.parse.urlencode({"text": text}), {"Content-Type": "application/x-www-form-urlencoded"})
                    response = connection.getresponse()
                    if response.status != 200 or len(response.read(HEADER)) != HEADER:
                        raise OSError("no sound")
                    while True:
                        piece = response.read1(16384)
                        if not piece:
                            break
                        made += len(piece)
                        self.used = time.monotonic()
                        before = time.monotonic()
                        yield piece
                        waited += time.monotonic() - before       # (time the listener took is not the engine's)
                except (OSError, http.client.HTTPException) as problem:
                    self._note_stop(problem, made / 2 / RATE, time.monotonic() - started - waited, time.monotonic() - self.used)
                    if self.proc and self.proc.poll() is not None and not made:
                        self.failed_at = time.monotonic()
                    raise CannotSay("the engine stopped") from None
            finally:
                connection.close()
            self._judge(made / 2 / RATE, time.monotonic() - started - waited)

    def _note_stop(self, problem: Exception, sound: float, took: float, quiet: float) -> None:
        """Why the engine stopped, for whoever looks into it (voice-engine-stops.json, the last 20). Never what was being said."""
        proc, ended = self.proc, None
        if proc:
            try:
                ended = proc.wait(timeout=1)     # (it may still be on its way out)
            except (OSError, subprocess.TimeoutExpired):
                pass
        path = self.cfg.state_dir / "voice-engine-stops.json"
        try:
            before = json.loads(path.read_text("utf-8")) if path.exists() else []
        except (OSError, ValueError):
            before = []
        row = {"at": round(time.time()), "size": self.running_size, "problem": type(problem).__name__, "number": getattr(problem, "errno", None),
               "engine": "closed by JARVIS" if proc is None else "still running" if ended is None else f"ended with {ended & 0xFFFFFFFF:#x}",
               "sound": round(sound, 2), "took": round(took, 2), "since_last_piece": round(quiet, 2), "free_memory_mb": _memory(free=True) // 1_000_000}
        try:
            path.write_text(json.dumps([*(before if isinstance(before, list) else []), row][-20:], indent=1), "utf-8")
        except OSError:
            pass

    def _whole(self, text: str):
        """The sentence to its end. Where the engine stops halfway through, it is made once more and goes on from there:
        a small jump in the sound is better than half a sentence."""
        sent = 0
        try:
            for piece in self._made(text):
                sent += len(piece)
                yield piece
            return
        except CannotSay:
            if not sent:
                raise
        self.close()                             # (a fresh engine, also where the old one is still on its way out)
        for piece in self._made(text):
            skip = min(sent, len(piece))
            sent -= skip
            if skip < len(piece):
                yield piece[skip:]

    def _judge(self, seconds: float, took: float) -> None:
        """The larger engine must make speech clearly faster than it is spoken. Where it does not, the smaller one takes over."""
        if self.running_size != "large" or seconds < 1.5:
            return
        self.late = self.late + 1 if took > seconds * 0.8 else 0
        if self.late >= 3:
            self.late = 0
            try:
                (voicemodels.folder(self.cfg) / "speak-slow").write_text("The larger voice engine was too slow on this computer.\n", "utf-8")
            except OSError:
                pass

    def say(self, text: str, speed: float = 1.0):
        """The sentence as raw 16-bit 24 kHz mono sound, piece by piece. Raises CannotSay before the first piece, not after."""
        pieces = paced(self._whole(sayable(text)), speed)
        first = next(pieces, None)
        if first is None:
            raise CannotSay("no sound")

        def rest():
            try:
                yield first
                yield from pieces
            finally:
                pieces.close()
        return rest()

    # ---------------------------------------------------------------- letting go
    def idle_check(self) -> None:
        if self.proc and not self.turn.locked() and time.monotonic() - self.used > QUIET:
            self.close()

    def close(self) -> None:
        with self.lock:
            proc, self.proc, self.running_size = self.proc, None, ""
        if proc and proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if proc:
            (voicemodels.folder(self.cfg) / "speak" / "engine.pid").unlink(missing_ok=True)
