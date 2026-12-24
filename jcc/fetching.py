"""Fetching a large file once, and keeping it only if it is the known one.

For what JARVIS gets by itself so that nobody has to find and install it: the tools for building software
(jcc/toolbox.py) and the AI that runs on this computer (jcc/ownai.py). Each file has a fixed address, size and SHA-256.
A download that was broken off carries on where it stopped, which matters for files of several gigabytes.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

SPARE = 1 << 30                 # what is left free on the disk besides the file itself
TRIES = 6                       # breaks in a row without a single new byte
OFFLINE = 2                     # the same before anything has arrived at all: there is no internet


class NotFetched(OSError):
    """Why it did not come, in words for the owner."""


class Stopped(NotFetched):
    """The owner stopped it. What has arrived is kept."""


def _digest(path: Path, stop=None) -> str:
    seen = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1 << 22):
            if stop and stop():
                raise Stopped("It was stopped.")
            seen.update(block)
    return seen.hexdigest()


def off() -> bool:
    """The tests fetch nothing from the internet (tests/helpers.py says so), also through the programs they start."""
    return os.environ.get("JCC_NO_FETCH") == "1"


def room(folder: Path, wanted: int) -> None:
    free = shutil.disk_usage(folder).free
    if free < wanted + SPARE:
        raise NotFetched(f"There is not enough room on this computer's disk. {said(wanted + SPARE)} must be free, and {said(free)} is.")


def said(size: float) -> str:
    return f"{size / 1e9:.1f} GB" if size >= 1e9 else f"{max(1, round(size / 1e6))} MB"


def get(url: str, size: int, digest: str, to: Path, step=lambda have: None, stop=None, open_=urllib.request.urlopen, wait=time.sleep) -> Path:
    """`url` as the file `to`. step(have): how many bytes are here. stop(): true once the owner has stopped it."""
    if off() and open_ is urllib.request.urlopen:
        raise NotFetched("Nothing is fetched in a test.")
    to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_name(to.name + ".part")
    have = part.stat().st_size if part.is_file() else 0
    if have > size:
        part.unlink()
        have = 0
    room(to.parent, size - have)
    broken, moved = 0, False
    while have < size:
        before = have
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "jarvis", **({"Range": f"bytes={have}-"} if have else {})})
            with open_(request, timeout=45) as answer:
                if have and getattr(answer, "status", 200) != 206:       # this server starts from the beginning again
                    have = before = 0
                with part.open("ab" if have else "wb") as out:
                    step(have)
                    while have < size and (block := answer.read(1 << 18)):
                        if stop and stop():
                            raise Stopped("It was stopped.")
                        if have + len(block) > size:
                            raise NotFetched("The download was not the file it should be, so it was not kept. Please try again.")
                        out.write(block)
                        have += len(block)
                        step(have)
        except NotFetched as problem:
            if not isinstance(problem, Stopped):
                part.unlink(missing_ok=True)
            raise
        except urllib.error.HTTPError as problem:
            if problem.code < 500 and problem.code != 429:
                raise NotFetched("The place it is published at did not give it. Try again later.") from None
        except OSError as problem:
            if getattr(problem, "errno", 0) == 28:
                raise NotFetched("This computer's disk is full.") from None
        if have >= size:
            break
        moved = moved or have > before
        broken = 0 if have > before else broken + 1
        if broken >= (TRIES if moved else OFFLINE):
            raise NotFetched("The download stopped. Check the internet connection, then try again: it carries on where it stopped.")
        for _ in range(min(20, 2 ** broken)):
            if stop and stop():
                raise Stopped("It was stopped.")
            wait(0.5)
    if _digest(part, stop) != digest:
        part.unlink(missing_ok=True)
        raise NotFetched("The download was not the file it should be, so it was not kept. Please try again.")
    part.replace(to)
    return to
