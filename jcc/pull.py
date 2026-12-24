"""What is in the panels JARVIS pulls up while its owner talks to it (jcc/static/nova-pullup.js draws them): the weather,
the day, and the things JARVIS has made. A coding job, a picture and a shape need nothing from here: the window has them.

The window says which panel it wants filled and gets plain values back, never markup. What comes from a calendar is other
people's writing: it is shown as text to its owner, and goes to no AI from here.
"""
from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime, timedelta

from jcc import memory
from jcc.vault import atomic_write, read_json

FRESH = 600                          # seconds a forecast or the day's calendar is good for: looked at twice, it is asked for once
ROWS = 24                            # things in one day's list
ASK_CALENDAR = ("List every event in my calendar for today, {day}, from all of my connected calendars. Answer with one line for each event, earliest "
                "first, exactly like this: HH:MM | title | place. Use the 24-hour clock in my own time zone. Write ALL DAY instead of the time for an "
                "all-day event, and leave the place empty when there is none. If there are no events, answer only NOTHING. If no calendar is connected, "
                "answer only NO CALENDAR. Write nothing else.")
_kept: dict[tuple, tuple[float, dict]] = {}
_lock = threading.Lock()


def _remembered(key: tuple, get, fresh: float = FRESH) -> dict:
    with _lock:
        at, value = _kept.get(key, (0.0, {}))
    if value and time.time() - at < fresh:
        return value
    value = get()
    with _lock:
        _kept[key] = (time.time(), value)
        while len(_kept) > 40:
            _kept.pop(next(iter(_kept)))
    return value


# ---------------------------------------------------------------------- the weather
def last_place(cfg) -> str:
    """The town whose weather was looked at last: "pull up the weather" means that one."""
    saved = read_json(cfg.state_dir / "pull.json", {})
    return str((saved if isinstance(saved, dict) else {}).get("place") or "")[:80]


def _keep_place(cfg, place: str) -> None:
    if place and place != last_place(cfg):
        cfg.state_dir.mkdir(parents=True, exist_ok=True)
        atomic_write(cfg.state_dir / "pull.json", json.dumps({"place": place[:80]}))


def forecast(cfg, place: str = "", fetch=None) -> dict:
    """The weather in a town, as the panel shows it. No place: the one looked at last."""
    place = " ".join(str(place or "").split()) or last_place(cfg)
    if not place:
        raise ValueError("Tell me which town, for example “the weather in Pune”. I’ll remember it.")
    got = _remembered(("weather", str(cfg.state_dir), place.lower()), lambda: memory.forecast(place, fetch))
    _keep_place(cfg, place)
    return got


# ---------------------------------------------------------------------- the day
def _today() -> datetime:
    return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)


def calendar_from(cfg) -> str:
    """Which connected calendar can be read: "outlook" (the app on this PC), "online" (Google, Microsoft...) or "none"."""
    from jcc import online, outlook
    if outlook.ticked(cfg) and outlook.settings(cfg)["on"]:
        return "outlook"
    return "online" if online.connected(cfg) else "none"


def day(cfg, reminders) -> dict:
    """Today, from what is on this computer: reminders and timers. The calendar takes longer and is asked for by itself."""
    start, end = _today().timestamp(), (_today() + timedelta(days=1)).timestamp()
    rows = sorted((r for r in reminders.listing() if start <= float(r.get("due") or 0) < end), key=lambda r: r["due"])
    return {"date": f"{_today():%A} {_today().day} {_today():%B}", "calendar": calendar_from(cfg),
            "items": [{"at": time.strftime("%H:%M", time.localtime(r["due"])), "title": str(r.get("text") or "")[:200],
                       "note": "Timer" if r.get("kind") == "timer" else "Reminder"} for r in rows[:ROWS]]}


def read_lines(text: str) -> list[dict] | None:
    """The events in a helper's answer (see ASK_CALENDAR). None when it is not the answer that was asked for."""
    rows = []
    for line in str(text or "").splitlines():
        found = re.fullmatch(r"[\s*\-]*(\d{1,2}:\d{2}|ALL DAY)\s*\|\s*([^|]+?)\s*(?:\|\s*(.*?)\s*)?", line.strip(), re.I)
        if found:
            at = found.group(1)
            rows.append({"at": "" if at.upper() == "ALL DAY" else at.zfill(5), "title": found.group(2)[:200], "note": (found.group(3) or "")[:120]})
    return rows[:ROWS] if rows else [] if re.search(r"^\W*NOTHING\W*$", str(text or ""), re.I | re.M) else None


def _outlook_day(cfg, run=None) -> dict:
    from jcc import outlook
    rows, problem = [], ""
    for account in outlook.ticked(cfg):
        try:
            rows += outlook.events(cfg, account, _today(), _today() + timedelta(days=1), run)
        except outlook.OutlookError as why:
            problem = str(why)
    if problem and not rows:
        raise ValueError(problem)
    items = [{"at": "" if r.get("all_day") else str(r.get("start") or "")[11:16], "title": str(r.get("subject") or "Busy")[:200], "note": str(r.get("where") or "")[:120]}
             for r in rows if isinstance(r, dict)]
    return {"items": sorted(items, key=lambda r: r["at"])[:ROWS], "problem": ""}


def calendar(cfg, ask, run=None) -> dict:
    """Today's events. `ask(request)` has the helper for online accounts look something up and gives its words
    (jcc/online.py, which can only read here). The request is always the one above: nothing an AI wrote goes into it."""
    source = calendar_from(cfg)
    if source == "none":
        return {"items": [], "problem": ""}

    def get() -> dict:
        if source == "outlook":
            return _outlook_day(cfg, run)
        text = ask(ASK_CALENDAR.format(day=f"{_today():%A %d %B %Y}"))
        if re.search(r"^\W*NO CALENDAR\W*$", str(text or ""), re.I | re.M):
            return {"items": [], "problem": "None of your connected accounts has a calendar. Say “connect my Google Calendar” to add one."}
        rows = read_lines(text)
        if rows is None:
            raise ValueError("your account gave no list of events")
        return {"items": rows, "problem": ""}
    return _remembered(("calendar", str(cfg.state_dir), f"{_today():%Y-%m-%d}", source), get)


# ---------------------------------------------------------------------- shapes
# The shapes jcc/static/nova-shapes.js can draw, and what people call them. (tests/test_pull.py keeps the two in step.)
SHAPES = {"knot": r"knot|trefoil", "ring": r"ring|torus|donut|doughnut", "sphere": r"sphere|ball|globe|planet", "cube": r"cube|box", "cylinder": r"cylinder|tube|can",
          "cone": r"cone", "pyramid": r"pyramid", "octahedron": r"octahedron|diamond", "icosahedron": r"icosahedron|d20", "spring": r"spring|helix|coil|spiral",
          "mobius": r"m[oö]bius(?: strip| band)?"}


def shape(words: str) -> str:
    """The shape some words mean, or "" when it is none of them."""
    return next((name for name, called in SHAPES.items() if re.fullmatch(r"(?:an? |the )?(?:" + called + r")(?: shape)?", str(words or "").strip().lower())), "")


# ---------------------------------------------------------------------- something JARVIS made
def made(cfg, ident: str = "", name: str = "") -> dict:
    """One thing from the library: by its id, or the newest whose name or contents have these words (the newest of all without)."""
    from jcc import artifacts
    try:
        if not ident:
            artifacts.sync(cfg)
            rows = artifacts.listing(cfg, str(name or "")[:200])
            if not rows:
                raise ValueError(f"I have not made anything called “{str(name)[:60]}”." if name else "I have not made anything yet.")
            ident = rows[0]["id"]
        got = artifacts.get(cfg, ident)
    except artifacts.ArtifactError as problem:
        raise ValueError(str(problem)) from None
    return {key: got.get(key) for key in ("id", "title", "kind", "lang", "code")}
