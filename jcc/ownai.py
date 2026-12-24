"""An AI that runs on this computer, fetched from inside JARVIS: no account, no key, no other app.

The program is llama.cpp's server (MIT) and the model is Google's Gemma 4 (Apache 2.0), each at a fixed version and kept
only if its size and SHA-256 are the known ones. Nothing is fetched until the owner has seen the size and pressed the button.
What is asked of it never leaves the computer: the server listens on this computer only, behind a key made for each
start, and is told never to use the network. It is started when it is needed and ended after a few quiet minutes, because
it takes some gigabytes of memory while it runs.
"""
from __future__ import annotations

import os
import secrets as random_key
import shutil
import socket
import subprocess
import tarfile
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from jcc import fetching, ownvoice, system
from jcc.jobs import scrub_env

ID = "own"                              # its name among the AI services (jcc/providers.py)
ENGINE = "https://github.com/ggml-org/llama.cpp/releases/download/b13368/"
# computer -> (name, size in bytes, SHA-256). There is no ready-made build for Macs with an Intel processor.
ENGINES = {"windows": ("llama-b13368-bin-win-vulkan-x64.zip", 30696248, "77549767d85ad0fa04d8c5823394baad7b24ee032e2f444b065c65d51e125a07"),
           "mac-arm": ("llama-b13368-bin-macos-arm64.tar.gz", 17629551, "615d610946ca893197d29d6fe4fced29db4a65aafc06c6883617902cdf8b066c")}
HUB = "https://huggingface.co/ggml-org/"
# One model for every computer: it did all that was asked of it in the trials, and its download is the smaller one.
# model -> (address, name, size in bytes, SHA-256, the least memory this computer must have)
MODELS = {
    "gemma-4-e2b": (HUB + "gemma-4-E2B-it-GGUF/resolve/2a8538c2e2d4687953a86c422c7c623cfd022880/", "gemma-4-E2B-it-Q4_0.gguf",
                    2841481184, "8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52", 7_500_000_000),
}
QUIET = 600                             # seconds without a request before it is ended
START = 120                             # seconds it may take to load the model
CANNOT = ("It knows less than ChatGPT or Claude and is slower. Without a graphics chip it is very slow. "
          "It cannot search the web, look at pictures or build software.")

_lock = threading.RLock()
_job: dict = {}                         # the download: {"thread", "stop", "done", "error"}
_run: dict = {}                         # the program: {"proc", "port", "key", "used", "failed"}


def folder(cfg) -> Path:
    return cfg.state_dir / "own-ai"


def model() -> str:
    """The model that suits this computer, or "" when none does."""
    if ownvoice.machine() not in ENGINES:
        return ""
    memory = ownvoice._memory()
    return next((name for name, row in MODELS.items() if memory >= row[4]), "")


def why_not() -> str:
    """Why this computer cannot have it, in words for the owner ("" when it can)."""
    if model():
        return ""
    machine = ownvoice.machine()
    if machine == "mac-intel":
        return "This Mac has an Intel processor, and the free AI needs a Mac with Apple silicon. ChatGPT, Claude and the free online services work on it."
    if machine in ENGINES:
        return "This computer has less than 8 GB of memory, which the free AI needs. ChatGPT, Claude and the free online services work on it."
    return "The free AI does not run on this kind of computer. ChatGPT, Claude and the free online services work on it."


def _program(cfg) -> Path:
    return folder(cfg) / ("engine-" + ENGINES[ownvoice.machine()][2][:12]) / ("llama-server.exe" if os.name == "nt" else "llama-server")


def _weights(cfg) -> Path:
    return folder(cfg) / MODELS[model()][1]


def present(cfg) -> bool:
    """Is all of it here? (Each file was checked against its SHA-256 before it got its name.)"""
    if not model():
        return False
    try:
        return _program(cfg).is_file() and _weights(cfg).stat().st_size == MODELS[model()][2]
    except OSError:
        return False


def _total() -> int:
    return MODELS[model()][2] + ENGINES[ownvoice.machine()][1]


def _here(cfg) -> int:
    """How many bytes of a download that was broken off are already here."""
    try:
        return _weights(cfg).with_name(_weights(cfg).name + ".part").stat().st_size
    except OSError:
        return 0


def status(cfg) -> dict:
    """What the window shows. Never starts anything."""
    can = bool(model())
    going = bool(_job.get("thread") and _job["thread"].is_alive())
    ready = can and present(cfg)
    return {"can": can, "why_not": why_not(), "cannot": CANNOT, "ready": ready, "fetching": going, "error": "" if going or ready else _job.get("error", ""),
            "size": _total() if can else 0, "size_said": fetching.said(_total()) if can else "",
            "done": (_job.get("done", 0) if going else _here(cfg)) if can and not ready else 0, "running": running()}


# ---------------------------------------------------------------- fetching it
def _unpack_engine(archive: Path, final: Path) -> None:
    """Every file of the archive, side by side: the program finds its parts next to itself."""
    work = Path(tempfile.mkdtemp(prefix=".new-", dir=final.parent))
    try:
        if archive.suffix == ".zip":
            with zipfile.ZipFile(archive) as pack:
                pack.extractall(work / "all")
        else:
            with tarfile.open(archive) as pack:
                pack.extractall(work / "all", filter="data")
        name = "llama-server.exe" if archive.suffix == ".zip" else "llama-server"
        place = next((p.parent for p in sorted((work / "all").rglob(name)) if p.is_file()), None)
        if place is None:
            raise fetching.NotFetched("The program could not be unpacked.")
        shutil.rmtree(final, ignore_errors=True)
        place.rename(final)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _fetch(cfg, get) -> None:
    home, engine, row = folder(cfg), ENGINES[ownvoice.machine()], MODELS[model()]
    stop = _job["stop"].is_set
    home.mkdir(parents=True, exist_ok=True)
    fetching.room(home, _total() - _here(cfg))
    if not _program(cfg).is_file():
        archive = get(ENGINE + engine[0], engine[1], engine[2], home / engine[0], lambda have: _job.update(done=have), stop)
        _unpack_engine(archive, _program(cfg).parent)
        archive.unlink(missing_ok=True)
    if not present(cfg):
        get(row[0] + row[1], row[2], row[3], home / row[1], lambda have: _job.update(done=engine[1] + have), stop)
    keep = {_program(cfg).parent.name, row[1], "engine.pid"}
    for old in home.iterdir():                                  # (an earlier version is not kept)
        if old.name not in keep:
            shutil.rmtree(old, ignore_errors=True) if old.is_dir() else old.unlink(missing_ok=True)


def _wanted(cfg) -> Path:
    """Here while the owner wants it and it has not all come yet."""
    return folder(cfg) / "wanted"


def fetch(cfg, get=fetching.get) -> dict:
    """Start fetching it, or carry on where it stopped. The owner pressed the button."""
    with _lock:
        going = _job.get("thread")
        if model() and not present(cfg) and not (going and going.is_alive()):
            folder(cfg).mkdir(parents=True, exist_ok=True)
            _wanted(cfg).touch()
            _job.clear()
            _job.update(done=_here(cfg), error="", stop=threading.Event())

            def run():
                try:
                    _fetch(cfg, get)
                except fetching.Stopped:
                    pass
                except fetching.NotFetched as problem:
                    _job["error"] = str(problem)
                except (OSError, ValueError, zipfile.BadZipFile, tarfile.TarError):
                    _job["error"] = "It could not be put on this computer. Try again."
            _job["thread"] = threading.Thread(target=run, daemon=True, name="own-ai-fetch")
            _job["thread"].start()
    return status(cfg)


def resume(cfg) -> None:
    """JARVIS was closed during the download: carry on with it by itself."""
    if _wanted(cfg).exists():
        fetch(cfg)


def pause(cfg, closing: bool = False) -> dict:
    """Stop the download. What has arrived is kept for the next time. closing: JARVIS ends, and carries on when it starts again."""
    if not closing:
        _wanted(cfg).unlink(missing_ok=True)
    thread = _job.get("thread")
    if thread and thread.is_alive():
        _job["stop"].set()
        thread.join(5)
    return status(cfg)


def remove(cfg) -> dict:
    """Take it off this computer again, and give the disk space back."""
    pause(cfg)
    close(cfg)
    with _lock:
        shutil.rmtree(folder(cfg), ignore_errors=True)
        _job.clear()
    return status(cfg)


# ---------------------------------------------------------------- running it
def running() -> bool:
    proc = _run.get("proc")
    return bool(proc and proc.poll() is None)


def key() -> str:
    return _run.get("key", "") if running() else ""


def _command(cfg, port: int, chip_only: bool) -> list[str]:
    threads = max(2, min(8, (os.cpu_count() or 4) // 2))
    return [str(_program(cfg)), "-m", str(_weights(cfg)), "--host", "127.0.0.1", "--port", str(port), "--alias", model(), "-c", "8192", "-np", "1",
            "-t", str(threads), "-cram", "512", "--reasoning", "off", "--offline", "--no-ui", "--no-slots", "--cors-origins", "localhost",
            *(["--device", "none"] if chip_only else [])]


def _answers(port: int) -> bool:
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/health", timeout=2) as answer:
            return answer.status == 200
    except OSError:
        return False


def _end_leftover(cfg) -> None:
    """If JARVIS was closed abruptly its engine may still be running. End that one only."""
    record = folder(cfg) / "engine.pid"
    try:
        pid = int(record.read_text("utf-8"))
        record.unlink(missing_ok=True)
        if pid > 0 and system.program_of(pid) == _program(cfg):
            system.kill_tree(pid)
    except (OSError, ValueError):
        pass


def _start(cfg, chip_only: bool) -> bool:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    secret = random_key.token_urlsafe(24)
    proc = subprocess.Popen(_command(cfg, port, chip_only), cwd=str(folder(cfg)), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=system.no_window(), env={**scrub_env(dict(os.environ)), "LLAMA_API_KEY": secret})
    ownvoice._tie(proc)
    _run.update(proc=proc, port=port, key=secret, used=time.monotonic())
    (folder(cfg) / "engine.pid").write_text(str(proc.pid), "utf-8")
    end = time.monotonic() + START
    while time.monotonic() < end and proc.poll() is None:
        if _answers(port):
            _run["chip_only"] = chip_only                     # (a graphics chip it cannot use is not tried at every start)
            return True
        time.sleep(0.2)
    close(cfg)
    return False


def open_(cfg) -> str:
    """Make sure it runs, and its address ("" when it cannot run)."""
    with _lock:
        _run["used"] = time.monotonic()
        if not running():
            if not present(cfg) or time.monotonic() - _run.get("failed", -1e9) < 60:
                return ""
            try:
                _end_leftover(cfg)
                if not (_start(cfg, _run.get("chip_only", False)) or not _run.get("chip_only") and _start(cfg, True)):
                    _run["failed"] = time.monotonic()
                    return ""
            except OSError:
                _run["failed"] = time.monotonic()
                return ""
            threading.Thread(target=_watch, args=(cfg, _run["proc"]), daemon=True, name="own-ai-quiet").start()
        return f"http://127.0.0.1:{_run['port']}/v1"


def used() -> None:
    _run["used"] = time.monotonic()


def _watch(cfg, proc) -> None:
    while proc.poll() is None:
        time.sleep(15)
        if time.monotonic() - _run.get("used", 0) > QUIET and _run.get("proc") is proc:
            close(cfg)


def close(cfg) -> None:
    with _lock:
        proc = _run.pop("proc", None)
        if proc and proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=5)
            except (OSError, subprocess.TimeoutExpired):
                pass
        if proc:
            (folder(cfg) / "engine.pid").unlink(missing_ok=True)
