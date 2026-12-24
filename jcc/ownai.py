"""An AI that runs on this computer, fetched from inside JARVIS: no account, no key, no other app.

The program is llama.cpp's server (MIT). The owner chooses between two of Google's models (Gemma 4, Apache 2.0),
which come from that program's own page. (NVIDIA's Nemotron 3.5 Bolt E2B was measured in December 2026 and left out: larger
than the light one and no better on requests it had not been tried on.) Each is at a fixed version and kept only if its size and SHA-256 are the known ones. Nothing is fetched until the owner has seen the size and pressed the button.
What is asked of it never leaves the computer: the server listens on this computer only, behind a key made for each
start, and is told never to use the network. It is started when it is needed and ended after a few quiet minutes, because
it takes some gigabytes of memory while it runs.
"""
from __future__ import annotations

import contextlib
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
HUB = "https://huggingface.co/"
# The smallest first. How they were compared: scripts/own_ai_compare.py.
# model -> (address, name, size in bytes, SHA-256, the least memory this computer must have)
MODELS = {
    "gemma-4-e2b": (HUB + "ggml-org/gemma-4-E2B-it-GGUF/resolve/2a8538c2e2d4687953a86c422c7c623cfd022880/", "gemma-4-E2B-it-Q4_0.gguf",
                    2841481184, "8e30dff3ac4c8434c49a7036fa15564bdbb6044e42bf04550bf1a096ad7e6a52", 7_500_000_000),
    "gemma-4-e4b": (HUB + "ggml-org/gemma-4-E4B-it-GGUF/resolve/8903cb408c7df39cde2ed15fac397e6d7be92951/", "gemma-4-E4B-it-Q4_0.gguf",
                    4590807392, "a555b900214b477d8880e7832e0b8925e139b0159640036b09fe472b6f2097f2", 15_000_000_000),
}
# What the owner reads about each: its name, who made it, and what it is like.
ABOUT = {
    "gemma-4-e2b": ("Light", "Google", "The quickest. Sometimes does more than you asked."),
    "gemma-4-e4b": ("Best", "Google", "Gets the most right. Slow without a strong graphics card."),
}
GRAPHICS = 5_500_000_000                # the memory of a graphics card that holds any of them
QUIET = 600                             # seconds without a request before it is ended
CALM = 3                                # seconds after an answer before another model takes its place
START = 120                             # seconds it may take to load the model
CANNOT = ("It knows less than ChatGPT or Claude and is slower. Without a graphics chip it is very slow. "
          "It cannot search the web, look at pictures or build software.")

_lock = threading.RLock()
_count = threading.Lock()
_job: dict = {}                         # the download: {"thread", "stop", "done", "error"}
_run: dict = {}                         # the program: {"proc", "port", "key", "used", "failed"}


def folder(cfg) -> Path:
    return cfg.state_dir / "own-ai"


def offers() -> list[str]:
    """The models this computer has the memory for, the smallest first."""
    memory = ownvoice._memory() if ownvoice.machine() in ENGINES else 0
    return [name for name, row in MODELS.items() if memory >= row[4]]


def _graphics() -> int:
    """The memory of the largest graphics card in bytes, as Windows has it written down (0: none, or not known)."""
    if os.name != "nt":
        return 0
    import winreg
    most = 0
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}") as cards:
            for i in range(winreg.QueryInfoKey(cards)[0]):
                try:
                    with winreg.OpenKey(cards, winreg.EnumKey(cards, i)) as card:
                        size = winreg.QueryValueEx(card, "HardwareInformation.qwMemorySize")[0]
                        most = max(most, size if isinstance(size, int) else 0)
                except OSError:                                 # (a driver that does not say, or a part only Windows may read)
                    continue
    except OSError:
        pass
    return most


def suggested() -> str:
    """The model that suits this computer best, or "" when none does. The larger ones only where a graphics chip carries
    them: a card with room for them, or a Mac, whose chip uses the computer's own memory."""
    can = offers()
    return "" if not can else can[-1] if ownvoice.machine() == "mac-arm" or _graphics() >= GRAPHICS else can[0]


def model(cfg) -> str:
    """The model that is used: the one that is here. Until one is, the one on its way, or the one that suits this computer."""
    can = offers()
    return next((name for name in can if _whole(cfg, name)), "") or _asked(cfg) or suggested()


def _asked(cfg) -> str:
    """The model whose download the owner wants, "" when none is wanted."""
    try:
        name = _wanted(cfg).read_text("utf-8").strip()
    except (OSError, ValueError):
        return ""
    return name if name in offers() else suggested()


def why_not() -> str:
    """Why this computer cannot have it, in words for the owner ("" when it can)."""
    if offers():
        return ""
    machine = ownvoice.machine()
    if machine == "mac-intel":
        return "This Mac has an Intel processor, and the free AI needs a Mac with Apple silicon. ChatGPT, Claude and the free online services work on it."
    if machine in ENGINES:
        return "This computer has less than 8 GB of memory, which the free AI needs. ChatGPT, Claude and the free online services work on it."
    return "The free AI does not run on this kind of computer. ChatGPT, Claude and the free online services work on it."


def _program(cfg) -> Path:
    return folder(cfg) / ("engine-" + ENGINES[ownvoice.machine()][2][:12]) / ("llama-server.exe" if os.name == "nt" else "llama-server")


def _weights(cfg, name: str = "") -> Path:
    return folder(cfg) / MODELS[name or model(cfg)][1]


def _whole(cfg, name: str) -> bool:
    """Is this model all here? (Each file was checked against its SHA-256 before it got its name.)"""
    try:
        return _weights(cfg, name).stat().st_size == MODELS[name][2]
    except OSError:
        return False


def present(cfg) -> bool:
    """Is there a model here, with the program that runs it?"""
    return any(_whole(cfg, name) for name in offers()) and _program(cfg).is_file()


def _total(name: str) -> int:
    return MODELS[name][2] + ENGINES[ownvoice.machine()][1]


def _here(cfg, name: str) -> int:
    """How many bytes of a download that was broken off are already here."""
    try:
        return _part(cfg, name).stat().st_size
    except OSError:
        return 0


def _part(cfg, name: str) -> Path:
    return _weights(cfg, name).with_name(_weights(cfg, name).name + ".part")


def status(cfg) -> dict:
    """What the window shows. Never starts anything. "models" has a row for each model this computer can run; the rest
    is about the one that is on its way, or else the one that is used (or suggested)."""
    can, best = offers(), suggested()
    going = bool(_job.get("thread") and _job["thread"].is_alive())
    ready, now = bool(can) and present(cfg), model(cfg) if can else ""
    coming = _job.get("model", "") if going else ""
    about = coming or (now if ready else _asked(cfg) or next((name for name in can if _here(cfg, name)), now))
    rows = []
    for name in can:
        title, maker, words = ABOUT.get(name, (name, "", ""))
        rows.append({"id": name, "title": title, "maker": maker, "about": words, "size": _total(name), "size_said": fetching.said(_total(name)), "best": name == best,
                     "ready": ready and name == now, "fetching": name == coming, "done": _job.get("done", 0) if name == coming else 0 if ready and name == now else _here(cfg, name)})
    return {"can": bool(can), "why_not": why_not(), "cannot": CANNOT, "ready": ready, "fetching": going, "error": "" if going else _job.get("error", ""),
            "size": _total(about) if can else 0, "size_said": fetching.said(_total(about)) if can else "", "models": rows, "model": now if ready else about, "came": bool(ready and not going and _job.get("came")),
            "done": next((row["done"] for row in rows if row["id"] == about), 0), "running": running()}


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


def _fetch(cfg, get, name: str) -> None:
    home, engine, row = folder(cfg), ENGINES[ownvoice.machine()], MODELS[name]
    stop = _job["stop"].is_set
    home.mkdir(parents=True, exist_ok=True)
    fetching.room(home, _total(name) - _here(cfg, name))
    if not _program(cfg).is_file():
        archive = get(ENGINE + engine[0], engine[1], engine[2], home / engine[0], lambda have: _job.update(done=have), stop)
        _unpack_engine(archive, _program(cfg).parent)
        archive.unlink(missing_ok=True)
    if not _whole(cfg, name):
        get(row[0] + row[1], row[2], row[3], home / row[1], lambda have: _job.update(done=engine[1] + have), stop)
    # Only now that the new one is here and checked does the one before go. An answer that is being given ends first.
    while running() and _busy(CALM) and not stop():
        time.sleep(0.5)
    with _lock:
        close(cfg)
        keep = {_program(cfg).parent.name, row[1]}
        for old in home.iterdir():                              # (nor is an earlier version kept)
            if old.name not in keep:
                shutil.rmtree(old, ignore_errors=True) if old.is_dir() else old.unlink(missing_ok=True)


def _wanted(cfg) -> Path:
    """Here while the owner wants it and it has not all come yet."""
    return folder(cfg) / "wanted"


def fetch(cfg, get=fetching.get, which: str = "") -> dict:
    """Start fetching a model, or carry on where it stopped. The owner pressed the button. which: the model they chose
    ("" the one that was on its way, or the one that suits this computer). One that is here is used until the new one is."""
    going = _job.get("thread")
    if which and which not in offers():
        raise ValueError("That model does not run on this computer.")
    if going and going.is_alive() and which and _job.get("model") != which:          # (they changed their mind: one at a time)
        _job["stop"].set()
        going.join(5)
    with _lock:
        name = which or _asked(cfg) or next((n for n in offers() if not present(cfg) and _here(cfg, n)), "") or model(cfg)
        going = _job.get("thread")
        if name and not (present(cfg) and model(cfg) == name) and not (going and going.is_alive()):
            folder(cfg).mkdir(parents=True, exist_ok=True)
            _wanted(cfg).write_text(name, "utf-8")
            _job.clear()
            stop = threading.Event()
            _job.update(done=_here(cfg, name), error="", stop=stop, model=name)

            def run():
                try:
                    _fetch(cfg, get, name)
                    _job["came"] = True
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


def remove(cfg, which: str = "") -> dict:
    """Take it off this computer again, and give the disk space back. which: only what has come of a model that is not used."""
    pause(cfg)
    if which in MODELS and present(cfg) and which != model(cfg):
        _part(cfg, which).unlink(missing_ok=True)
        _job.clear()
        return status(cfg)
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
    return [str(_program(cfg)), "-m", str(_weights(cfg)), "--host", "127.0.0.1", "--port", str(port), "--alias", model(cfg), "-c", "8192", "-np", "1",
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


@contextlib.contextmanager
def answering():
    """Around each answer: until it is over the program is neither ended nor changed for another model."""
    with _count:
        _run["answers"] = _run.get("answers", 0) + 1
    try:
        yield
    finally:
        with _count:
            _run["answers"] -= 1
        _run["used"] = time.monotonic()


def _busy(calm: float) -> bool:
    return bool(_run.get("answers")) or time.monotonic() - _run.get("used", 0) < calm


def _watch(cfg, proc) -> None:
    while proc.poll() is None:
        time.sleep(15)
        if not _busy(QUIET) and _run.get("proc") is proc:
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
