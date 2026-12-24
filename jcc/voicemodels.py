"""The models JARVIS listens and speaks with on this computer: fetched once, and checked.

Speaking: JARVIS's own voice, a small program and its model (jcc/ownvoice.py). Listening: everything that hears runs on this computer, in the JARVIS window (jcc/static/nova-ears.js):
- ONNX Runtime Web, which runs the models (Microsoft, MIT).
- Silero VAD: is someone speaking right now (MIT).
- Smart Turn: has the person finished what they were saying, or only paused (Daily / pipecat, BSD 2-clause).
- openWakeWord's "hey jarvis": was the name said (code Apache 2.0; its makers license the model files CC BY-NC-SA 4.0,
  free for non-commercial use, so JARVIS never ships them: each person's JARVIS fetches them from where they are published).
- Moonshine: writes down what was said, on this PC, for anyone without a transcription key (Useful Sensors, MIT).
- CAM++: whose voice it was, for those who switch on "Answer only my voice" (WeSpeaker, trained on VoxCeleb; Apache 2.0).

None of them is in the installer. Each file is fetched from where its makers publish it, at a fixed version, and kept
only if its size and SHA-256 are the known ones, so a changed or damaged download is never used. They live in the state
folder ("voice-models") and the window loads them from this computer's own service, never from the internet.
"""
from __future__ import annotations

import hashlib
import json
import platform
import threading
import time
import urllib.request
from pathlib import Path

from jcc import system

ORT = "https://cdn.jsdelivr.net/npm/onnxruntime-web@1.31.1/dist/"
SILERO = "https://raw.githubusercontent.com/snakers4/silero-vad/446da2ad95fc90d67a3b12e12ea3f5410b9b3ec4/src/silero_vad/data/"
TURN = "https://huggingface.co/pipecat-ai/smart-turn-v3/resolve/f766f81d3cfdf7737ac64aad813d91bbfd56bf93/"
WAKE = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
MOON = "https://huggingface.co/onnx-community/moonshine-base-ONNX/resolve/b1e9b6aae3c3c7298f10c3798393fdf38e8fbbad/"
WHOSE = "https://huggingface.co/Wespeaker/wespeaker-voxceleb-campplus/resolve/acf623ad8ca746e50baa432255cf8fc57c669c45/"
POCKET = "https://github.com/kyutai-labs/pocket-tts/releases/download/v4.0.1/"          # (code MIT)
POCKET_MODEL = "https://huggingface.co/kyutai/pocket-tts-without-voice-cloning/resolve/0fc18535ef60b43603130f82832a2b6dbbe6b04b/languages/"      # (CC BY 4.0)

# name: (where it comes from, size in bytes, SHA-256)
FILES: dict[str, tuple[str, int, str]] = {
    "ort.wasm.min.js": (ORT + "ort.wasm.min.js", 53796, "b8a78c408c40da65fdc8ba0846f7b2948e92a4c6d6b23cc8e4165e428ad95443"),
    "ort-wasm-simd-threaded.mjs": (ORT + "ort-wasm-simd-threaded.mjs", 24738, "30ed0b5cd1182ede931fea448afb567d4dc705ec957af09f108a2be5f770dac3"),
    "ort-wasm-simd-threaded.wasm": (ORT + "ort-wasm-simd-threaded.wasm", 14848852, "4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d"),
    "silero_vad.onnx": (SILERO + "silero_vad.onnx", 2204103, "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"),
    "smart-turn-v3.2-cpu.onnx": (TURN + "smart-turn-v3.2-cpu.onnx", 8679182, "2bb026316b14a660486a75b1733cd3fbab8c2fd0314dc9af7be49f8cca967e4f"),
    "melspectrogram.onnx": (WAKE + "melspectrogram.onnx", 1087958, "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f"),
    "embedding_model.onnx": (WAKE + "embedding_model.onnx", 1326578, "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f"),
    "hey_jarvis_v0.1.onnx": (WAKE + "hey_jarvis_v0.1.onnx", 1271370, "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb"),
    "moonshine-encoder.onnx": (MOON + "onnx/encoder_model_int8.onnx", 20488801, "4edb38db96b52ddee5a3b25d2211bb6394f9a9a2d95f67bce0e8c861da018a4d"),
    "moonshine-decoder.onnx": (MOON + "onnx/decoder_model_merged_int8.onnx", 42427261, "45febab0347ffbe1326459e092ae20a2cfda10ca33ab018b3c299247284de61b"),
    "moonshine-tokenizer.json": (MOON + "tokenizer.json", 3761754, "7b913404bdd039af4756783218af4440bc07fb7d6d8258d677e34f95b3ec416f"),
    "campplus.onnx": (WHOSE + "voxceleb_CAM++.onnx", 29292449, "b50810498b5bcf5773d086f6993d344476bd0c88b566a41e8d801aaf8461efad"),
    "pocket-tts-windows.zip": (POCKET + "pocket-tts-3.3.0-x86_64-pc-windows-msvc.zip", 7914990, "98753041f2e65744b989776f87bccb93f1f574a08afe1890c5427ec94cd6309c"),
    "pocket-tts-mac-arm.tar.gz": (POCKET + "pocket-tts-3.3.0-aarch64-apple-darwin.tar.gz", 7696220, "ee9ca6c7c000ee72c5846e3a8ba01d08f56636d94a614d2259c3f12b8fd69afa"),
    "pocket-tts-mac-intel.tar.gz": (POCKET + "pocket-tts-3.3.0-x86_64-apple-darwin.tar.gz", 8376592, "f04baa94d4fc47a689cc9f11ca2b0ba869dc002f9e78e15d387c6ecaeb1d654b"),
    "speak-large-model.safetensors": (POCKET_MODEL + "english_2026-10/model.safetensors", 219029196, "4c56cbd171c63e8a26ea61f5d48b8a0cd8f3c51f4652c0ab9a19bfcced8c931d"),
    "speak-large-tokenizer.json": (POCKET_MODEL + "english_2026-10/tokenizer.json", 245020, "f498428e1eafee50492f7be13dc9bfafcfc12e508cd0eb1b01c92ecd5d8c6687"),
    "speak-small-model.safetensors": (POCKET_MODEL + "english_18m_refl_2026-10/model.safetensors", 111728528, "4e7a106c1ac5e3c43226565df57523184e574127c4c30c1ea6aadc4ba5e9bafb"),
    "speak-small-tokenizer.model": (POCKET_MODEL + "english_18m_refl_2026-10/tokenizer.model", 59339, "d461765ae179566678c93091c5fa6f2984c31bbe990bf1aa62d92c64d91bc3f6"),
}


def _speaking_program() -> tuple[str, ...]:
    """The archive with the speaking program for this computer (none on Linux or Windows for ARM)."""
    intel = platform.machine().lower() in ("amd64", "x86_64")
    if system.kind() == "windows":
        return ("pocket-tts-windows.zip",) if intel else ()
    if system.kind() == "mac":
        return ("pocket-tts-mac-intel.tar.gz",) if intel else ("pocket-tts-mac-arm.tar.gz",)
    return ()


# What each part of listening needs. "hear" is always wanted while voice is used; the others only when switched on.
PACKS: dict[str, tuple[str, ...]] = {
    "hear": ("ort.wasm.min.js", "ort-wasm-simd-threaded.mjs", "ort-wasm-simd-threaded.wasm", "silero_vad.onnx", "smart-turn-v3.2-cpu.onnx"),
    "wake": ("melspectrogram.onnx", "embedding_model.onnx", "hey_jarvis_v0.1.onnx"),
    "write": ("moonshine-encoder.onnx", "moonshine-decoder.onnx", "moonshine-tokenizer.json"),     # writing down, without a key
    "whose": ("campplus.onnx",),                 # telling its owner's voice from others (jcc/voiceprint.py)
    # JARVIS's own voice: one of the two, chosen by jcc/ownvoice.py for this computer.
    "speak-large": (*_speaking_program(), "speak-large-model.safetensors", "speak-large-tokenizer.json") if _speaking_program() else (),
    "speak-small": (*_speaking_program(), "speak-small-model.safetensors", "speak-small-tokenizer.model") if _speaking_program() else (),
}
TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm", ".onnx": "application/octet-stream",
         ".json": "application/json", ".txt": "text/plain"}

_lock = threading.RLock()                       # (fetch answers with status, which takes it again)
_fetching: dict[str, dict] = {}       # pack: {"done": bytes so far, "total": bytes, "error": "", "started": time}


def folder(cfg) -> Path:
    return Path(cfg.state_dir) / "voice-models"


def good(path: Path, size: int, digest: str) -> bool:
    try:
        if path.stat().st_size != size:
            return False
        hasher = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1 << 20), b""):
                hasher.update(block)
        return hasher.hexdigest() == digest
    except OSError:
        return False


_checked: dict[str, tuple[float, int, bool]] = {}      # path: (modified time, size, good) so a 15 MB file is hashed once


def present(cfg, name: str) -> bool:
    source, size, digest = FILES[name]
    path = folder(cfg) / name
    try:
        info = path.stat()
    except OSError:
        return False
    key = str(path)
    seen = _checked.get(key)
    if seen and seen[0] == info.st_mtime and seen[1] == info.st_size:
        return seen[2]
    ok = good(path, size, digest)
    _checked[key] = (info.st_mtime, info.st_size, ok)
    return ok


def pack_status(cfg, pack: str) -> dict:
    """{"ready": bool, "size": bytes, "fetching": {...} or None, "available": bool}"""
    names = PACKS[pack]
    if not names:
        return {"ready": False, "size": 0, "fetching": None, "available": False}
    with _lock:
        busy = dict(_fetching[pack]) if pack in _fetching else None
    return {"ready": all(present(cfg, n) for n in names), "size": sum(FILES[n][1] for n in names), "fetching": busy, "available": True}


def status(cfg) -> dict:
    """What listening needs: {"hear": pack_status, ...}. (Speaking has its own: ownvoice.status.)"""
    return {pack: pack_status(cfg, pack) for pack in PACKS if not pack.startswith("speak")}


def _download(url: str, size: int, progress, into) -> None:
    """Straight into the file `into`: the largest model is too big to hold in memory for this."""
    request = urllib.request.Request(url, headers={"User-Agent": "jarvis-voice-models"})
    got = 0
    with urllib.request.urlopen(request, timeout=60) as answer:
        while True:
            block = answer.read(1 << 18)
            if not block:
                break
            got += len(block)
            if got > size:
                raise OSError("more arrived than the known file holds")
            into.write(block)
            progress(len(block))


def fetch(cfg, pack: str, get=None) -> dict:
    """Start fetching a pack in the background (does nothing if it is there or already coming). Returns status(cfg)."""
    if pack not in PACKS or not PACKS[pack]:
        raise ValueError("Unknown voice part.")
    names = [n for n in PACKS[pack] if not present(cfg, n)]
    with _lock:
        if not names or pack in _fetching and not _fetching[pack].get("error"):
            return status(cfg)
        job = {"done": 0, "total": sum(FILES[n][1] for n in names), "error": "", "started": time.time()}
        _fetching[pack] = job

    def run():
        place = folder(cfg)
        try:
            place.mkdir(parents=True, exist_ok=True)
            for name in names:
                url, size, digest = FILES[name]

                def step(n):
                    with _lock:
                        job["done"] += n
                partial = place / (name + ".part")
                try:
                    with partial.open("wb") as into:
                        if get:
                            into.write(get(url))
                        else:
                            _download(url, size, step, into)
                    if get:
                        step(partial.stat().st_size)
                    if not good(partial, size, digest):
                        raise OSError(f"{name} did not arrive as the known file, so it was not kept")
                    partial.replace(place / name)
                finally:
                    partial.unlink(missing_ok=True)
            with _lock:
                _fetching.pop(pack, None)
        except Exception as problem:  # noqa: BLE001 - said to the owner; trying again starts afresh
            with _lock:
                job["error"] = ("Could not fetch JARVIS's own voice: " if pack.startswith("speak") else "Could not fetch the listening models: ") + str(problem)[:200]
    threading.Thread(target=run, daemon=True, name="voice-models-" + pack).start()
    return status(cfg)


def file_for(cfg, name: str) -> tuple[bytes, str] | None:
    """A model or runtime file for the window: (bytes, content type), or None if it is not a known, checked file."""
    if name not in FILES or not present(cfg, name):
        return None
    try:
        data = (folder(cfg) / name).read_bytes()
    except OSError:
        return None
    return data, TYPES.get(Path(name).suffix, "application/octet-stream")


def manifest(cfg) -> str:
    return json.dumps({"files": {n: {"size": s} for n, (_, s, _) in FILES.items()}, "packs": PACKS, "status": status(cfg)})
