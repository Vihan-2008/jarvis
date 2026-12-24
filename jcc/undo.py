"""Putting back what JARVIS's own tools changed: "undo that".

What can honestly be put back is small and exact: the text a box held before JARVIS filled it, a tick box JARVIS ticked or
cleared, what was on the clipboard, the volume and the brightness, where a window was, and a file JARVIS wrote (its
earlier words, or no file if there was none). What cannot be: anything sent, submitted, published, paid for or deleted,
a button that was pressed, a command that was run. JARVIS says so instead of pretending.

Each of those steps is written down here at the moment it is done, with how things were before and how JARVIS left them.
Undoing first checks that the thing is still as JARVIS left it: if its owner has changed it since, it is not touched.

The record holds earlier text and clipboard contents, so it is kept like this:
- only on this computer, in JARVIS's own data (which no tool, phone, backup or moving file reaches);
- never anything from a password box, and nothing that looks like a key or password;
- for HALF_AN_HOUR, and no more than MOST steps a chat;
- gone when its chat is deleted (jcc/erase.py).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

from jcc.redact import redact
from jcc.vault import atomic_write, read_json

HALF_AN_HOUR = 30 * 60
MOST = 30
MOST_TEXT = 20_000            # characters of earlier text kept for one step
KINDS = ("field", "tick", "clipboard", "volume", "brightness", "window", "file")
CHAT = re.compile(r"[0-9A-Za-z-]{6,64}")
CANNOT = ("Anything that was sent, submitted, published, paid for or deleted, a button that was pressed and a command that was run "
          "cannot be undone by JARVIS.")


def _path(cfg, chat: str) -> Path | None:
    return cfg.state_dir / "undo" / f"{chat}.json" if CHAT.fullmatch(str(chat or "")) else None


def _read(cfg, chat: str, now: float | None = None) -> list[dict]:
    path, now = _path(cfg, chat), time.time() if now is None else now
    rows = read_json(path, []) if path else []
    return [row for row in rows if isinstance(row, dict) and row.get("kind") in KINDS and now - float(row.get("at") or 0) < HALF_AN_HOUR] if isinstance(rows, list) else []


def _write(cfg, chat: str, rows: list[dict]) -> None:
    path = _path(cfg, chat)
    if not path:
        return
    if not rows:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(path, json.dumps(rows[-MOST:]))


def fit(entry) -> dict | None:
    """One step as it may be kept, or None when it may not be: an unknown kind, text too long to keep, or anything that
    looks like a password or key (then the step simply cannot be undone)."""
    if not isinstance(entry, dict) or entry.get("kind") not in KINDS:
        return None
    kept = {"kind": entry["kind"]}
    for name in ("before", "after"):
        value = entry.get(name)
        if isinstance(value, str):
            if len(value) > MOST_TEXT or redact(value) != value:
                return None
        elif not (value is None or isinstance(value, (bool, int, float)) or (isinstance(value, list) and len(value) == 4 and all(isinstance(n, int) for n in value))):
            return None
        kept[name] = value
    for name, most in (("name", 120), ("title", 200), ("path", 600)):
        if entry.get(name) is not None:
            kept[name] = str(entry[name])[:most]
    if entry.get("h") is not None:
        kept["h"] = int(entry["h"])
    return kept


def add(cfg, chat: str, request: str, entry, now: float | None = None) -> bool:
    """Write down one step that can be put back. request: the id of the request it was done for."""
    kept = fit(entry)
    if not kept or not _path(cfg, chat):
        return False
    now = time.time() if now is None else now
    rows = _read(cfg, chat, now)
    rows.append({**kept, "id": f"{int(now * 1000)}-{len(rows)}", "request": str(request)[:80], "at": now})
    _write(cfg, chat, rows)
    return True


def last(cfg, chat: str, whole: bool = False, now: float | None = None) -> list[dict]:
    """What "undo that" means, newest first: the last step, or (whole) every step of the last request that changed anything."""
    rows = _read(cfg, chat, now)
    if not rows:
        return []
    if not whole:
        return [rows[-1]]
    return [row for row in reversed(rows) if row["request"] == rows[-1]["request"]]


def drop(cfg, chat: str, idents, now: float | None = None) -> None:
    """These steps are settled (put back, or found changed by their owner): they are not offered again."""
    gone = {str(ident) for ident in idents or ()}
    _write(cfg, chat, [row for row in _read(cfg, chat, now) if row["id"] not in gone])


def forget(cfg, chats) -> None:
    """The chats are deleted for good: nothing of what was kept for undoing in them stays."""
    for chat in chats or ():
        path = _path(cfg, chat)
        if path:
            path.unlink(missing_ok=True)


def tidy(cfg, now: float | None = None) -> None:
    """Records older than half an hour go, whether or not anything was undone (called when JARVIS starts, and now and then)."""
    folder = cfg.state_dir / "undo"
    for path in folder.glob("*.json") if folder.is_dir() else []:
        if not _read(cfg, path.stem, now):
            path.unlink(missing_ok=True)
        else:
            _write(cfg, path.stem, _read(cfg, path.stem, now))


def words(entry: dict) -> str:
    """One step in a few words, for the report of what was put back."""
    kind, name = entry["kind"], str(entry.get("name") or "")
    return {"field": f'the text in "{name}"', "tick": f'the tick box "{name}"', "clipboard": "the clipboard", "volume": "the volume",
            "brightness": "the brightness", "window": f'where "{name or "the window"}" was', "file": f'the file {Path(str(entry.get("path") or "")).name}'}[kind]
