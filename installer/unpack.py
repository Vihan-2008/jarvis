"""Unpacks the program that shows JARVIS's window, several pieces at the same time.

    python -I unpack.py ARCHIVE FOLDER [--progress]

It is in both packages (runtime/unpack.py) and is run by install.ps1 and install.sh with the Python JARVIS carries. The
archive (made by desktop_runtime.py) is one line saying what it is, one line of JSON listing the files and the pieces, and
then the pieces: the files' content end to end, cut into equal lengths and each compressed by itself, so that each can be
unpacked on a processor core of its own. Every piece carries its own checksum (xz does), and a damaged one is an error.
--progress prints how far it is, as whole numbers from 0 to 100, for the installers' windows.
"""
from __future__ import annotations

import json
import lzma
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FIRST = b"JARVIS-PACK 1\n"
STEP = 1 << 20


def contents(archive: Path) -> tuple[dict, int]:
    """What is in the archive, and where its first piece starts."""
    with open(archive, "rb") as f:
        if f.readline(64) != FIRST:
            raise ValueError("this is not a JARVIS archive")
        return json.loads(f.readline()), f.tell()


def unpack(archive: Path, folder: Path, said=None) -> None:
    listed, start = contents(archive)
    folder = Path(folder)
    spans, at = [], 0                                     # (where each file's content is in the whole: from, to, its path)
    made = set()
    for name, size, mode, link in listed["files"]:
        parts = name.split("/")
        if ".." in parts or name.startswith("/") or "\\" in name or ":" in name:
            raise ValueError(f"{name}: not a name this archive may hold")
        path = folder.joinpath(*parts)
        if path.parent not in made:
            path.parent.mkdir(parents=True, exist_ok=True)
            made.add(path.parent)
        if link:
            continue
        with open(path, "wb") as f:
            f.truncate(size)
        if size:
            spans.append((at, at + size, path))
        at += size
    total, done, lock, shown = at, 0, threading.Lock(), -1

    def report(count: int) -> None:
        nonlocal done, shown
        with lock:
            done += count
            now = done * 100 // max(total, 1)
            if said and now != shown:
                shown = now
                said(now)

    def piece(where: tuple[int, int, int, int]) -> None:
        """One piece: (where it is in the archive, its length there, where its content starts in the whole, its length)."""
        offset, packed, position, size = where
        end = position + size
        mine = [s for s in spans if s[0] < end and s[1] > position]
        index, out = 0, None
        reader = lzma.LZMADecompressor()
        try:
            with open(archive, "rb") as f:
                f.seek(offset)
                while packed or not reader.needs_input:
                    chunk = f.read(min(STEP, packed)) if reader.needs_input else b""
                    if reader.needs_input and not chunk:
                        break
                    packed -= len(chunk)
                    data = memoryview(reader.decompress(chunk, STEP))
                    report(len(data))
                    while data:
                        first, last, path = mine[index]
                        if out is None:
                            out = open(path, "r+b")
                            out.seek(position - first)
                        here = data[:last - position]
                        out.write(here)
                        position += len(here)
                        data = data[len(here):]
                        if position == last:
                            out.close()
                            out, index = None, index + 1
                    if reader.eof:
                        break
        finally:
            if out:
                out.close()
        if not reader.eof or position != end:
            raise ValueError("the archive is not complete")

    pieces, offset, position = [], start, 0
    for packed, size in listed["pieces"]:
        pieces.append((offset, packed, position, size))
        offset, position = offset + packed, position + size
    if position != total:
        raise ValueError("the archive is not complete")
    with ThreadPoolExecutor(max(1, len(pieces))) as pool:
        list(pool.map(piece, pieces))
    if os.name != "nt":
        for name, size, mode, link in listed["files"]:
            path = folder / name
            if link:
                goes = os.path.normpath(os.path.join(os.path.dirname(name), link)).split("/")
                if link.startswith("/") or goes[0] != name.split("/")[0]:
                    raise ValueError(f"{name}: points outside the program")
                path.symlink_to(link)
            else:
                path.chmod(mode)


def main(argv: list[str]) -> int:
    said = (lambda percent: print(percent, flush=True)) if "--progress" in argv else None
    archive, folder = [a for a in argv[1:] if not a.startswith("--")]
    try:
        unpack(Path(archive), Path(folder), said)
    except (OSError, ValueError, lzma.LZMAError, IndexError) as problem:
        print(problem, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
