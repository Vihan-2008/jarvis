"""A browser of JARVIS's own for a Mac that has none it can use.

The Browser panel and the reviewer drive a hidden browser of the Chromium family. Windows always has Edge; many Macs have
only Safari, which cannot be driven that way. For those JARVIS fetches chrome-headless-shell once, from where Google
publishes it for exactly this (Chrome for Testing), at a fixed version, and keeps it only if its size and SHA-256 are the
known ones. It has no window, is not in Applications and changes nothing about the browser its owner uses.
"""
from __future__ import annotations

import hashlib
import platform
import shutil
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from jcc import system

VERSION = "159.0.8154.112"
SOURCE = "https://storage.googleapis.com/chrome-for-testing-public/" + VERSION + "/{0}/chrome-headless-shell-{0}.zip"
# kind of Mac: (its name there, size in bytes, SHA-256)
FILES = {"arm64": ("mac-arm64", 105866992, "8f64b835cbc04ab0a6f6cf014fcf5b1acd97bc386045e96d5e3d8fddc9714a54"),
         "x86_64": ("mac-x64", 112225692, "07deeee4d25bd2e561f7c5c215dd777e0d691f2088956f73d473323a8d3075a8")}
UNPACKED = 300 * 1024 * 1024            # (about 220 MB: more than this is not that file)
NAME = "chrome-headless-shell"

_lock = threading.Lock()
_job: dict = {}                         # {"done": bytes, "total": bytes, "error": "", "thread": Thread} while it is fetched


def folder() -> Path:
    from jcc.config import load
    return load().state_dir / "browser"


def _chip() -> str:
    return "arm64" if platform.machine() == "arm64" else "x86_64"


def path(place: Path | None = None) -> Path:
    name = FILES[_chip()][0]
    return (place or folder()) / VERSION / f"{NAME}-{name}" / NAME


def present(place: Path | None = None) -> str | None:
    found = path(place)
    return str(found) if found.is_file() else None


def possible() -> bool:
    return system.kind() == "mac"


def unpack(archive: Path, target: Path) -> None:
    """The archive's files into `target`, each allowed to run when it was (Python's own unpacking forgets that)."""
    root = target.resolve()
    with zipfile.ZipFile(archive) as pack:
        rows = pack.infolist()
        if sum(row.file_size for row in rows) > UNPACKED:
            raise OSError("the browser's archive is larger than it should be")
        for row in rows:
            to = (target / row.filename).resolve()
            mode = row.external_attr >> 16
            if not to.is_relative_to(root) or (mode & 0o170000) == 0o120000:
                raise OSError("the browser's archive holds a file that does not belong there")
            if row.is_dir():
                to.mkdir(parents=True, exist_ok=True)
                continue
            to.parent.mkdir(parents=True, exist_ok=True)
            with pack.open(row) as source, to.open("wb") as out:
                shutil.copyfileobj(source, out, 1 << 20)
            to.chmod(0o755 if mode & 0o100 else 0o644)


def _get(url: str, size: int, digest: str, to: Path, step) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "jarvis-browser"})
    seen, got = hashlib.sha256(), 0
    with urllib.request.urlopen(request, timeout=60) as answer, to.open("wb") as out:
        while block := answer.read(1 << 20):
            got += len(block)
            if got > size:
                break
            seen.update(block)
            out.write(block)
            step(len(block))
    if got != size or seen.hexdigest() != digest:
        raise OSError("the browser did not arrive as the known file, so it was not kept")


def _fetch(place: Path, get) -> None:
    name, size, digest = FILES[_chip()]
    place.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=".fetching-", dir=place))
    try:
        def step(count):
            _job["done"] += count
        get(SOURCE.format(name), size, digest, work / "browser.zip", step)
        unpack(work / "browser.zip", work / "new")
        final = place / VERSION
        shutil.rmtree(final, ignore_errors=True)
        (work / "new").rename(final)
        for old in place.iterdir():                      # (an earlier version is not kept)
            if old != final and old != work:
                shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def fetch(place: Path | None = None, get=None) -> dict:
    """Start fetching it, unless it is there or on its way. Returns how far it is: {"ready", "part", "error"}."""
    place = place or folder()
    with _lock:
        running = _job.get("thread")
        if not present(place) and not (running and running.is_alive()):
            _job.clear()
            _job.update(done=0, total=FILES[_chip()][1], error="")

            def run():
                try:
                    _fetch(place, get or _get)
                except (OSError, ValueError, zipfile.BadZipFile) as problem:
                    _job["error"] = str(problem)[:200] or "it could not be fetched"
            _job["thread"] = threading.Thread(target=run, daemon=True, name="own-browser")
            _job["thread"].start()
    return progress(place)


def progress(place: Path | None = None) -> dict:
    return {"ready": bool(present(place)), "part": round(_job.get("done", 0) / _job["total"], 2) if _job.get("total") else 0.0,
            "error": _job.get("error", "")}


def wait(seconds: float = 600, stop=None, place: Path | None = None) -> str | None:
    """Fetch it if need be and wait until it is there. Its path, or None when it did not come."""
    fetch(place)
    until = time.monotonic() + seconds
    while time.monotonic() < until and not (stop and stop()):
        job = _job.get("thread")
        if present(place) or not (job and job.is_alive()):
            break
        time.sleep(0.3)
    return present(place)
