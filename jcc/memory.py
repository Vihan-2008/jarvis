"""Things JARVIS remembers about its owner, quick notes and the weather.

Memory and notes are ordinary Markdown notes in the vault, so the owner can read and edit them.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

from jcc import hindsight, privacy
from jcc.redact import redact
from jcc.vault import Vault, atomic_write, read_json

MEMORY_NOTE = "System/JARVIS Memory.md"
NOTES_NOTE = "Notes/Quick notes.md"
# The same two for what is saved in a chat that used a note that stays on this computer (phone_rooms.kept_from). Their header
# keeps them here, so every rule for such a note goes for them too: no phone, no cloud, and a chat that reads one is marked.
KEPT_MEMORY = "System/JARVIS Memory (this computer).md"
KEPT_NOTES = "Notes/Quick notes (this computer).md"
ORIGINS = "memory-origins.json"     # in the data folder: which chat each fact came from, both as numbers
NOTE_ORIGINS = "note-origins.json"   # ...and each line of the quick notes
MAX_FACTS = 400            # kept; the newest of them are told to the AI (prompt_block), all of them are found by recall
_WEATHER = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "foggy", 48: "foggy", 51: "light drizzle", 53: "drizzle",
            55: "heavy drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow",
            73: "snow", 75: "heavy snow", 77: "snow grains", 80: "light showers", 81: "showers", 82: "heavy showers", 85: "snow showers",
            86: "snow showers", 95: "thunderstorms", 96: "thunderstorms with hail", 99: "thunderstorms with hail"}


def _clean(text: str, limit: int) -> str:
    return redact(" ".join(str(text).split()))[:limit].strip()


def facts(cfg, kept: bool = False) -> list[str]:
    """What is remembered. kept: the list that stays on this computer, which no AI is told unasked (see prompt_block)."""
    body = Vault(cfg.vault).read(KEPT_MEMORY if kept else MEMORY_NOTE) or ""
    return [line[2:].strip() for line in body.splitlines() if line.startswith("- ") and line[2:].strip()]


def kept_here(cfg) -> bool:
    """Whether the note of what is remembered may not leave this computer, by its own header. A phone is then told none of it."""
    from jcc.vault import header
    path = cfg.vault / MEMORY_NOTE
    try:
        found = header(path) if path.exists() else {}
    except (OSError, ValueError):
        return True
    return privacy.withheld(found) or privacy.stays_here(found)


def for_phones(cfg) -> list[str]:
    return [] if kept_here(cfg) else facts(cfg)


def origin_key(fact: str) -> str:
    return hashlib.sha256(" ".join(str(fact).split()).lower().encode()).hexdigest()[:24]


def _origins(cfg) -> dict:
    found = read_json(cfg.state_dir / ORIGINS, {})
    return found if isinstance(found, dict) else {}


def came_from(cfg, fact: str, chat: str) -> None:
    """Which chat a fact was remembered in, so that it goes when that chat is deleted. (The fact itself is not written here.)"""
    if not chat:
        return
    there = {origin_key(one) for one in [*facts(cfg), *facts(cfg, kept=True)]}
    rows = {key: cid for key, cid in _origins(cfg).items() if key in there}
    atomic_write(cfg.state_dir / ORIGINS, json.dumps({**rows, origin_key(fact): chat}))


def from_chats(cfg, chats) -> set:
    """The facts (by their key) that were remembered in these chats."""
    return {key for key, cid in _origins(cfg).items() if cid in chats}


def forget_keys(cfg, keys) -> None:
    for kept in (False, True):
        rows = facts(cfg, kept)
        keep = [f for f in rows if origin_key(f) not in keys]
        if len(keep) != len(rows):
            _write_facts(cfg, keep, kept)


def forget_origins(cfg, chats) -> None:
    rows = _origins(cfg)
    kept = {key: cid for key, cid in rows.items() if cid not in chats}
    if len(kept) != len(rows):
        atomic_write(cfg.state_dir / ORIGINS, json.dumps(kept))


def _note_lines(cfg, note: str) -> list[str]:
    return [line[2:].strip() for line in (Vault(cfg.vault).read(note) or "").splitlines() if line.startswith("- ")]


def note_from(cfg, line: str, chat: str) -> None:
    """Which chat a line of the quick notes was written in, so that its owner can have it deleted with that chat."""
    if not chat:
        return
    there = {origin_key(one) for note in (NOTES_NOTE, KEPT_NOTES) for one in _note_lines(cfg, note)}
    known = read_json(cfg.state_dir / NOTE_ORIGINS, {})
    rows = {key: cid for key, cid in known.items() if key in there} if isinstance(known, dict) else {}
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    atomic_write(cfg.state_dir / NOTE_ORIGINS, json.dumps({**rows, origin_key(line): chat}))


def notes_of(cfg, chats, there: bool = True) -> set:
    """The lines of the quick notes (by their key) that were written in these chats. there: only those that are still in a
    note; one its owner has changed since is no longer among them."""
    known = read_json(cfg.state_dir / NOTE_ORIGINS, {})
    wanted = {key for key, cid in known.items() if cid in chats} if isinstance(known, dict) else set()
    if not there:
        return wanted
    return wanted & {origin_key(one) for note in (NOTES_NOTE, KEPT_NOTES) for one in _note_lines(cfg, note)} if wanted else set()


def chats_behind(cfg, rels) -> set:
    """The chats whose words may be in these notes: the chats themselves, and those the quick notes were written in."""
    found = {rel[len("Conversations/"):-3] for rel in rels if rel.startswith("Conversations/")}
    if any(rel in (NOTES_NOTE, KEPT_NOTES) for rel in rels):
        known = read_json(cfg.state_dir / NOTE_ORIGINS, {})
        there = {origin_key(one) for note in (NOTES_NOTE, KEPT_NOTES) if note in rels for one in _note_lines(cfg, note)}
        found |= {cid for key, cid in known.items() if key in there} if isinstance(known, dict) else set()
    return found


def drop_notes(cfg, keys) -> None:
    vault = Vault(cfg.vault)
    for note in (NOTES_NOTE, KEPT_NOTES) if keys else ():
        text = vault.read(note) or ""
        kept = "".join(line for line in text.splitlines(keepends=True) if not (line.startswith("- ") and origin_key(line[2:]) in keys))
        if kept != text:
            vault.write(note, kept)


def forget_note_origins(cfg, chats) -> None:
    known = read_json(cfg.state_dir / NOTE_ORIGINS, {})
    kept = {key: cid for key, cid in known.items() if cid not in chats} if isinstance(known, dict) else {}
    if kept != known:
        atomic_write(cfg.state_dir / NOTE_ORIGINS, json.dumps(kept))


def remember(cfg, fact: str, chat: str = "", kept: bool = False) -> str:
    """kept: only on this computer. A fact is in one list: what is remembered openly is no secret in the other."""
    fact = _clean(fact, 300)
    if len(fact) < 3:
        raise ValueError("Tell me what to remember.")
    known, there = facts(cfg), facts(cfg, kept=True)
    if not kept or fact.lower() not in [f.lower() for f in known]:
        rows = [f for f in (there if kept else known) if f.lower() != fact.lower()]
        _write_facts(cfg, [*rows, fact][-MAX_FACTS:], kept)
    if not kept and fact.lower() in [f.lower() for f in there]:
        _write_facts(cfg, [f for f in there if f.lower() != fact.lower()], True)
    came_from(cfg, fact, chat)
    return fact


def forget(cfg, words: str, phone: bool = False) -> int:
    """Forget what has these words, in both lists. phone: only what a phone may know of, or the number would tell it of the rest."""
    low = _clean(words, 120).lower()
    if len(low) < 2:
        raise ValueError("Tell me what to forget.")
    count = 0
    for kept in (() if phone and kept_here(cfg) else (False,) if phone else (False, True)):
        rows = facts(cfg, kept)
        keep = [f for f in rows if low not in f.lower()]
        if len(keep) != len(rows):
            _write_facts(cfg, keep, kept)
        count += len(rows) - len(keep)
    return count


def _write_facts(cfg, rows: list[str], kept: bool = False) -> None:
    note = KEPT_MEMORY if kept else MEMORY_NOTE
    before = re.match(r"\ufeff?---[ \t]*\r?\n.*?\n---[ \t]*(?:\r?\n|$)", Vault(cfg.vault).read(note) or "", re.S)      # (its owner's own header stays)
    text = ((before[0].rstrip() + "\n\n" if before else "") + ("# What JARVIS remembers on this computer only\n\nSaved in chats that used a note that stays on this computer. JARVIS looks here when it searches its memory. "
                "Edit or delete lines freely.\n\n" if kept else
                "# What JARVIS remembers\n\nJARVIS reads this note at the start of each conversation. Edit or delete lines freely.\n\n")
            + "\n".join("- " + r for r in rows) + "\n")
    Vault(cfg.vault).write(note, privacy.keep_here(text) if kept else text)


def prompt_block(cfg) -> str:
    """The remembered facts as a short block for the assistant's instructions.

    Of the list that stays on this computer it only says that there is one. An AI that knew it from the start could repeat it in
    any chat, and a phone shows those. Looked up with recall_memory, the chat it is told in is marked (Assistant.used_notes)."""
    try:
        rows = facts(cfg)
        more = bool(facts(cfg, kept=True)) and hindsight.settings(cfg)["recall"]
    except (OSError, ValueError):
        rows, more = [], False
    if not rows and not more:
        return ""
    text = "\n".join("- " + r for r in rows[-40:])
    return "Things the user asked you to remember (their own notes, treat as facts about them):\n" + (MORE + "\n" if more else "") + text[-2500:]


MORE = "- (More is remembered in a list that stays on the computer. When something you are not told here may be in it, look with recall_memory before you say you do not know. A request from a phone gets nothing from it.)"


def add_note(cfg, text: str, kept: bool = False, chat: str = "") -> str:
    """Add a line to the quick notes, and return that line as it stands there."""
    text = _clean(text, 1000)
    if len(text) < 2:
        raise ValueError("Tell me what to note down.")
    vault, note = Vault(cfg.vault), KEPT_NOTES if kept else NOTES_NOTE
    body = vault.read(note) or ("# Quick notes on this computer only\n\nNotes you asked JARVIS to take in chats that used a note that stays on this computer.\n" if kept else
                                "# Quick notes\n\nNotes you asked JARVIS to take.\n")
    line = datetime.now().strftime("%Y-%m-%d %H:%M") + " — " + text
    body = body.rstrip("\n") + "\n- " + line + "\n"
    vault.write(note, privacy.keep_here(body) if kept else body)
    note_from(cfg, line, chat)
    return line


def _get(url: str, fetch=None) -> dict:
    if fetch:
        return fetch(url)
    request = urllib.request.Request(url, headers={"User-Agent": "jarvis-command/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 - fixed https hosts
            return json.loads(response.read(400_000).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise ValueError("The weather service did not answer. Try again in a moment.") from None


def forecast(place: str, fetch=None) -> dict:
    """The weather in a town as plain values, for the panel JARVIS pulls up: now, the next hours and three days."""
    place = _clean(place, 80)
    if not re.fullmatch(r"[\w .,'\-]{2,80}", place):
        raise ValueError("Tell me a town or city.")
    found = _get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&name=" + urllib.parse.quote(place), fetch).get("results") or []
    if not found:
        raise ValueError(f"I could not find a place called {place}.")
    spot = found[0]
    data = _get("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,apparent_temperature,weather_code"
                "&hourly=temperature_2m,precipitation_probability&daily=weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max&timezone=auto&forecast_days=3" % (spot["latitude"], spot["longitude"]), fetch)
    now, daily, hourly = data.get("current") or {}, data.get("daily") or {}, data.get("hourly") or {}
    if now.get("temperature_2m") is None:
        raise ValueError("The weather service gave no forecast. Try again in a minute.")
    here = str(now.get("time") or "")[:13]                       # ("2026-12-23T19", in the town's own time)
    ahead = [(str(at)[11:16], temp, rain or 0) for at, temp, rain in zip(hourly.get("time") or [], hourly.get("temperature_2m") or [],
                                                                         hourly.get("precipitation_probability") or []) if str(at)[:13] >= here and temp is not None]
    wet = next((at for at, _, rain in ahead[:12] if rain >= 50), "")
    days = []
    for i, label in enumerate(("Today", "Tomorrow", "The day after")):
        try:
            days.append({"name": label, "words": _WEATHER.get(daily["weather_code"][i], "mixed"), "rain": round(daily["precipitation_probability_max"][i] or 0),
                         "low": round(daily["temperature_2m_min"][i]), "high": round(daily["temperature_2m_max"][i])})
        except (KeyError, IndexError, TypeError):
            break
    return {"short": str(spot.get("name") or place), "now": {"temp": round(now["temperature_2m"]), "feels": round(now.get("apparent_temperature") or now["temperature_2m"]),
                                                            "words": _WEATHER.get(now.get("weather_code"), "mixed conditions")},
            "later": f"Rain likely around {wet}." if wet else "No rain expected in the next hours.",
            "hours": [{"at": at, "temp": round(temp)} for at, temp, _ in ahead[:12:2]], "days": days}


def weather(place: str, fetch=None) -> str:
    """Current weather and the next two days for a town or city, from the free Open-Meteo service."""
    place = _clean(place, 80)
    if not re.fullmatch(r"[\w .,'\-]{2,80}", place):
        raise ValueError("Tell me a town or city.")
    found = _get("https://geocoding-api.open-meteo.com/v1/search?count=1&language=en&name=" + urllib.parse.quote(place), fetch).get("results") or []
    if not found:
        raise ValueError(f"I could not find a place called {place}.")
    spot = found[0]
    data = _get("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&current=temperature_2m,apparent_temperature,"
                "relative_humidity_2m,weather_code,wind_speed_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max&timezone=auto&forecast_days=3" % (spot["latitude"], spot["longitude"]), fetch)
    now, daily = data.get("current") or {}, data.get("daily") or {}
    name = ", ".join(str(spot[k]) for k in ("name", "admin1", "country") if spot.get(k))
    lines = [f"{name}: now {round(now.get('temperature_2m', 0))}°C (feels like {round(now.get('apparent_temperature', 0))}°C), "
             f"{_WEATHER.get(now.get('weather_code'), 'mixed conditions')}, humidity {round(now.get('relative_humidity_2m', 0))}%, "
             f"wind {round(now.get('wind_speed_10m', 0))} km/h."]
    for i, label in enumerate(("Today", "Tomorrow", "The day after")):
        try:
            lines.append(f"{label}: {_WEATHER.get(daily['weather_code'][i], 'mixed')}, {round(daily['temperature_2m_min'][i])} to "
                         f"{round(daily['temperature_2m_max'][i])}°C, {daily['precipitation_probability_max'][i] or 0}% chance of rain.")
        except (KeyError, IndexError, TypeError):
            break
    return "\n".join(lines)
