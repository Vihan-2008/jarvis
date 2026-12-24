"""The holograms its owner makes: a name and eleven numbers each, and two small still pictures.

One fixed drawing (jcc/static/holo/own.js) shows all of them. What is kept here only sets it: a shape from a list, a colour
as a hue, how much of this and that. Nothing kept, asked for or brought in is ever code, a colour written out, or a file name,
and everything goes through `clean`, whoever it comes from: the page, an AI, or a file that somebody was sent.
"""
from __future__ import annotations

import base64
import binascii
import json
import re
import secrets
import threading
import time

from jcc import placement
from jcc.customise import _words
from jcc.vault import atomic_write, read_json

FILE, FOLDER = "holograms.json", "holograms"
SHAPES = ("orb", "cube", "crystal", "ring", "knot", "flower", "shell")
MATERIALS = ("metal", "glass", "pearl", "threads", "sparks")
AROUND = ("nothing", "rings", "moons", "dust")
MOVES = ("float", "turn", "breathe", "flow")
# What can be set -> (the least, the most, what it is when it was not said). The first four are places in the lists above.
SETTINGS = {"shape": (0, len(SHAPES) - 1, 0), "made": (0, len(MATERIALS) - 1, 0), "around": (0, len(AROUND) - 1, 0), "move": (0, len(MOVES) - 1, 0),
            "hue": (0, 359, 250), "hue2": (0, 359, 300), "vivid": (0, 100, 60), "glow": (0, 100, 40), "ripple": (0, 100, 0), "twist": (0, 100, 0), "speed": (0, 100, 40)}
MOST, MOST_NAME, MOST_PICTURE = 30, 24, 200_000
ID = re.compile(r"own-[0-9a-f]{8}")
PICTURE = re.compile(r"/holo/(own-[0-9a-f]{8})(-day)?\.webp")

_LOCK = threading.RLock()
_GONE: dict = {}               # where the settings are -> what was deleted last, for Undo: (hologram, its place, its pictures, was it in use)


def clean(settings) -> dict:
    """The settings as they are kept: every one there is, each a whole number within its limits. ValueError for anything else."""
    if not isinstance(settings, dict) or set(settings) - set(SETTINGS):
        raise ValueError("Those are not the settings of a hologram.")
    out = {}
    for name, (least, most, usual) in SETTINGS.items():
        value = settings.get(name, usual)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not least <= value <= most:
            raise ValueError("Those are not the settings of a hologram.")
        out[name] = int(round(value))
    return out


def _name(value) -> str:
    name = _words(value if isinstance(value, str) else "", MOST_NAME).strip()
    if not name:
        raise ValueError("Give your hologram a name.")
    return name


def _picture(value) -> bytes:
    """A still picture the page took of it, as a data: address. Only a small WebP is taken."""
    head = "data:image/webp;base64,"
    if not isinstance(value, str) or not value.startswith(head) or len(value) > MOST_PICTURE * 4 // 3 + 100:
        raise ValueError("The picture of the hologram could not be kept.")
    try:
        data = base64.b64decode(value[len(head):], validate=True)
    except (binascii.Error, ValueError):
        data = b""
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP" or int.from_bytes(data[4:8], "little") + 8 != len(data):
        raise ValueError("The picture of the hologram could not be kept.")
    return data


def _at(cfg, which: str, day: bool = False):
    return cfg.state_dir / FOLDER / (which + ("-day" if day else "") + ".webp")


def made(cfg) -> list[dict]:
    """All of them, oldest first. One that somebody broke in the file is left out, the others stay."""
    kept, out = read_json(cfg.state_dir / FILE, []), []
    for one in kept if isinstance(kept, list) else []:
        try:
            if not ID.fullmatch(one["id"]) or any(other["id"] == one["id"] for other in out):
                continue
            out.append({"id": one["id"], "name": _name(one["name"]), "stamp": int(one["stamp"]), "settings": clean(one["settings"])})
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    return out[:MOST]


def _write(cfg, holograms: list[dict]) -> list[dict]:
    atomic_write(cfg.state_dir / FILE, json.dumps(holograms, ensure_ascii=False, indent=1))
    return holograms


def _pictures(cfg, which: str, night: bytes, day: bytes) -> None:
    (cfg.state_dir / FOLDER).mkdir(parents=True, exist_ok=True)
    _at(cfg, which).write_bytes(night)
    _at(cfg, which, True).write_bytes(day)


def save(cfg, which: str, name, settings, pictures) -> dict:
    """A new one (`which` is ""), or other settings for one there is. -> it, and all of them"""
    name, settings = _name(name), clean(settings)
    if not isinstance(pictures, dict):
        raise ValueError("The picture of the hologram could not be kept.")
    night, day = _picture(pictures.get("night")), _picture(pictures.get("day"))
    with _LOCK:
        holograms = made(cfg)
        old = next((one for one in holograms if one["id"] == which), None)
        if which and not old:
            raise ValueError("That hologram is not there any more.")
        if any(one is not old and one["name"].casefold() == name.casefold() for one in holograms):
            raise ValueError("You already have one called " + name + ". Give this one another name.")
        if not old and len(holograms) >= MOST:
            raise ValueError(f"There is room for {MOST} holograms. Delete one first.")
        stamp = max(int(time.time() * 1000), old["stamp"] + 1 if old else 0)       # (so no window shows the picture it had)
        one = {"id": which or "own-" + secrets.token_hex(4), "name": name, "stamp": stamp, "settings": settings}
        _pictures(cfg, one["id"], night, day)
        holograms = [one if other is old else other for other in holograms] if old else [*holograms, one]
        return {"hologram": one, "made": _write(cfg, holograms)}


def remove(cfg, which: str) -> dict:
    """Deletes it. Until another one is deleted, or JARVIS stops, `restore` brings it back."""
    with _LOCK:
        holograms = made(cfg)
        at = next((i for i, one in enumerate(holograms) if one["id"] == which), None)
        if at is None:
            raise ValueError("That hologram is not there any more.")
        one = holograms.pop(at)
        pictures = []
        for day in (False, True):
            try:
                pictures.append(_at(cfg, which, day).read_bytes())
            except OSError:
                pictures.append(b"")
        used = placement.prefs(cfg).get("nv-hologram") == which
        _GONE[str(cfg.state_dir)] = (one, at, pictures, used)
        _write(cfg, holograms)
        for day in (False, True):
            _at(cfg, which, day).unlink(missing_ok=True)
        if used:
            placement.set_pref(cfg, "nv-hologram", "")
        return {"hologram": one, "made": holograms, "used": used}


def restore(cfg) -> dict:
    with _LOCK:
        gone = _GONE.get(str(cfg.state_dir))
        if not gone:
            raise ValueError("There is nothing to bring back.")
        one, at, pictures, used = gone
        holograms = made(cfg)
        if len(holograms) >= MOST:
            raise ValueError(f"There is room for {MOST} holograms. Delete one first.")
        if any(other["name"].casefold() == one["name"].casefold() for other in holograms):
            raise ValueError("You already have one called " + one["name"] + ".")
        _pictures(cfg, one["id"], *pictures)
        holograms.insert(at, one)
        _write(cfg, holograms)
        if used:
            placement.set_pref(cfg, "nv-hologram", one["id"])
        _GONE.pop(str(cfg.state_dir), None)
        return {"hologram": one, "made": holograms, "used": used}


def picture(cfg, path: str) -> bytes | None:
    """The still picture behind /holo/own-….webp."""
    found = PICTURE.fullmatch(path)
    try:
        return _at(cfg, found[1], bool(found[2])).read_bytes() if found else None
    except OSError:
        return None
