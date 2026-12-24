"""“Get everything ready”: opens the apps its owner put on a list, one after another, and puts each one in its place.

There is no list to begin with: what is on it, in which order and where each thing goes is the owner's own choice, kept in
ready.json in JARVIS's data folder. An app that is open already is moved, not opened twice. What is missing, does not open
or will not go where it should is said plainly, and the rest carry on.
"""
from __future__ import annotations

import json
import re
import threading
import time
import webbrowser
from pathlib import Path
from urllib.parse import urlparse

from jcc import arrange, system
from jcc.vault import atomic_write, read_json

MOST = 12                       # things on the list
KINDS = ("app", "site", "playlist", "project")
WHERE = {**arrange.GOES, "any": ""}
NOT_HERE = "Opening and placing your apps is only available on Windows and macOS for now."
OPENS_WITHIN = 20.0             # seconds an app has to show a window
ANY_WINDOW_AFTER = 6.0          # after this long, a new window under another name is taken for it
_EXTRA = re.compile(r"\b(?:uninstall|readme|read me|release notes|documentation|manual|website|help|license)\b", re.I)


class ReadyError(ValueError):
    """The list cannot be kept or run, said in words for its owner."""


# ---------------------------------------------------------------------- the list
def _site(address: str) -> str:
    """A web address as it is kept: https, a real host name, nothing that could be another kind of link."""
    text = str(address or "").strip()
    text = text if re.match(r"https?://", text, re.I) else "https://" + text
    parsed = urlparse(text)
    if parsed.scheme.lower() not in ("http", "https") or parsed.username or not re.fullmatch(r"(?:[\w-]+\.)+[a-z]{2,}|localhost", (parsed.hostname or "").lower()) or \
            len(text) > 500 or re.search(r"\s", text):
        raise ReadyError("That is not a web address I can open.")
    return text


def _playlist(link: str) -> str:
    found = re.search(r"(?:open\.spotify\.com/(?:[\w-]+/)?playlist/|^spotify:playlist:|^)([A-Za-z0-9]{22})(?:[?/#].*)?$", str(link or "").strip())
    if not found:
        raise ReadyError("That is not a link to a Spotify playlist.")
    return found.group(1)


def clean(row, cfg) -> dict:
    """One line of the list, checked: whatever sent it, only what can be opened safely is kept."""
    if not isinstance(row, dict):
        raise ReadyError("That list could not be read.")
    kind, name, target = str(row.get("kind") or "app"), " ".join(str(row.get("name") or "").split())[:80], str(row.get("target") or "").strip()
    place = str(row.get("place") or "any")
    if kind not in KINDS or place not in arrange.PLACES:
        raise ReadyError("That list could not be read.")
    try:
        screen = max(0, min(9, int(row.get("screen") or 0)))
    except (TypeError, ValueError):
        screen = 0
    if kind == "site":
        target = _site(target or name)
        name = re.sub(r"^www\.", "", urlparse(target).hostname or "") if not name or "/" in name or "." in name else name
    elif kind == "playlist":
        target = _playlist(target)
        name = "Spotify playlist" if not name or "/" in name or ":" in name else name
    elif kind == "project":
        if target not in cfg.projects:
            raise ReadyError("That project is not in JARVIS any more.")
        name = cfg.projects[target].name
    else:
        target = ""
        if not name or re.search(r"[\"\'`$;|&<>\\/:]", name):
            raise ReadyError("Give just the app’s name.")
    return {"kind": kind, "name": name, "target": target, "place": place, "screen": screen}


def items(cfg) -> list[dict]:
    """The list as kept. A line that can no longer be read (a project that was removed) is left out."""
    saved = read_json(cfg.state_dir / "ready.json", {})
    rows = []
    for row in ((saved if isinstance(saved, dict) else {}).get("items") or [])[:MOST]:
        try:
            rows.append(clean(row, cfg))
        except ReadyError:
            continue
    return rows


def save(cfg, rows) -> list[dict]:
    if not isinstance(rows, list):
        raise ReadyError("That list could not be read.")
    if len(rows) > MOST:
        raise ReadyError(f"The list holds {MOST} things. Take one out to add another.")
    kept = []
    for row in rows:
        row = clean(row, cfg)
        if not any(_same(row, other) for other in kept):
            kept.append(row)
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    atomic_write(cfg.state_dir / "ready.json", json.dumps({"items": kept}, ensure_ascii=False))
    return kept


def _same(a: dict, b: dict) -> bool:
    return a["kind"] == b["kind"] and (a["target"] == b["target"] if a["target"] else a["name"].lower() == b["name"].lower())


def named(cfg, apps, words: str) -> dict:
    """What a person means by a name: a web address, a Spotify playlist's link, an installed app, or a project."""
    words = " ".join(str(words or "").split())
    if re.search(r"spotify\.com/(?:[\w-]+/)?playlist/|^spotify:playlist:", words, re.I):
        return {"kind": "playlist", "name": "", "target": words}
    found = apps.find(words.lower())
    if found:
        return {"kind": "app", "name": apps.shown(found[0])}
    if re.fullmatch(r"(?:https?://)?(?:[\w-]+\.)+[a-z]{2,}(?:[/?#]\S*)?", words, re.I):
        return {"kind": "site", "name": "", "target": words}
    for key, project in cfg.projects.items():
        if words.lower() in (key.lower(), project.name.lower()):
            return {"kind": "project", "name": project.name, "target": key}
    from jcc import quick
    if quick.SITES.get(words.lower()):
        return {"kind": "site", "name": words.title(), "target": quick.SITES[words.lower()]}
    near = quick.near(words, list(apps.items))
    raise ReadyError(f"No app called {words[:60]} is installed." + (f" Did you mean {near[0]}?" if near else " For a website, give its address."))


def add(cfg, apps, words: str, place: str = "") -> dict:
    """Put something on the list by its name, or change where it goes when it is there already."""
    rows = items(cfg)
    one = clean({**named(cfg, apps, words), "place": place or "any"}, cfg)
    there = next((row for row in rows if _same(row, one)), None)
    if there and not place:
        raise ReadyError(f"{there['name']} is on the list already.")
    if there:
        there["place"] = one["place"]
    else:
        used = {row["place"] for row in rows}
        one["place"] = place or next((side for side in ("left", "right") if side not in used), "behind")
        rows.append(one)
    save(cfg, rows)
    return there or one


def remove(cfg, words: str) -> dict:
    rows, low = items(cfg), " ".join(str(words or "").lower().split())
    found = next((r for r in rows if r["name"].lower() == low), None) or next((r for r in rows if low and low in r["name"].lower()), None)
    if not found:
        raise ReadyError(f"{str(words)[:60]} is not on the list.")
    save(cfg, [r for r in rows if r is not found])
    return found


def joined(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1] if names else ""


# ---------------------------------------------------------------------- opening it all
class Ready:
    """Runs the list, one thing after another, on a thread of its own. `emit(what, **fields)` tells the window; the rest
    are the real thing unless a test passes a stand-in."""

    def __init__(self, cfg, apps, emit, win=None, put=None, screens=None, start=None, sleep=None, clock=None):
        self.cfg, self.apps, self.emit = cfg, apps, emit
        self._win, self.put, self._screens = win, put or arrange.put, screens
        self.start_one = start or self._start
        self.sleep, self.clock = sleep or time.sleep, clock or time.monotonic
        self.lock = threading.Lock()
        self.halt = threading.Event()
        self.thread: threading.Thread | None = None
        self.now: dict | None = None               # the run on screen: {"live", "items": [{"name", "where", "state", "note"}]}
        self.shown = 0.0                           # when the list was last on screen, for "add Discord to that"

    # -- what the window asks for
    def screens(self) -> list[dict]:
        from jcc import screens
        return (self._screens or screens.screens)()

    def win(self):
        if self._win is None:
            from jcc.voice_tools import _Windows
            self._win = _Windows()
        return self._win

    def view(self) -> dict:
        """Everything the list's own panel needs: what is on it, and what could be."""
        if system.kind() not in ("windows", "mac"):
            return {"can": False, "why": NOT_HERE, "items": [], "run": None}
        self.shown = time.time()
        self.apps.refresh(force=not self.apps.names)
        names = sorted({self.apps.shown(n) for n in self.apps.items if not _EXTRA.search(n)}, key=str.lower)
        rows = arrange.listed(self.win())
        now_open = [n for n in names if arrange.app_window(n, rows, browsers=True)][:12]
        found = self.screens()
        return {"can": True, "items": items(self.cfg), "apps": names[:1500], "open": now_open, "run": self.now,
                "projects": [{"key": key, "name": p.name} for key, p in self.cfg.projects.items()][:200],
                "screens": [{"number": s["number"], "label": "Main screen" if s["main"] else f"Screen {s['number']}"} for s in found]}

    def busy(self) -> bool:
        return bool(self.thread and self.thread.is_alive())

    def recent(self) -> bool:
        """Is the list what "that" means just now? (It is running, or was on screen in the last two minutes.)"""
        return self.busy() or time.time() - self.shown < 120

    # -- running
    def run(self, chat: str = "") -> list[dict]:
        """Begin. Returns the list; empty when nothing has been chosen yet (the window is then asked to show the choosing)."""
        if system.kind() not in ("windows", "mac"):
            raise ReadyError(NOT_HERE)
        rows = items(self.cfg)
        self.shown = time.time()
        if not rows:
            self.emit("ready", chat=chat, choose=True)
            return []
        with self.lock:
            if self.busy():
                return rows
            self.halt.clear()
            self.now = {"live": True, "items": [{"name": r["name"], "where": WHERE[r["place"]], "state": "next", "note": ""} for r in rows]}
            self.thread = threading.Thread(target=self._run, args=(rows, chat), daemon=True, name="get-ready")
        self._tell(chat, begin=True)
        self.thread.start()
        return rows

    def show(self, chat: str = "") -> None:
        """Have the window show the list, to be changed."""
        if system.kind() not in ("windows", "mac"):
            raise ReadyError(NOT_HERE)
        self.shown = time.time()
        self.emit("ready", chat=chat, choose=True)

    def do(self, what: str, name: str = "", place: str = "", chat: str = ""):
        """What was asked for in words: run, show, or add or remove one thing. Returns the list, or the line that changed."""
        if what == "run":
            return self.run(chat)
        if what == "show":
            return self.show(chat)
        if what not in ("add", "remove"):
            raise ReadyError("Say run, show, add or remove.")
        if system.kind() not in ("windows", "mac"):
            raise ReadyError(NOT_HERE)
        one = add(self.cfg, self.apps, name, place if place in arrange.PLACES else "") if what == "add" else remove(self.cfg, name)
        self.shown = time.time()
        self.emit("ready", chat=chat, list=items(self.cfg))
        return one

    def stop(self) -> bool:
        """No more is opened. What is open stays open. True when it was running."""
        going = self.busy()
        self.halt.set()
        return going

    def _tell(self, chat: str, say: str = "", **more) -> None:
        self.shown = time.time()
        self.emit("ready", chat=chat, run=json.loads(json.dumps(self.now)), say=say, **more)

    def _run(self, rows: list[dict], chat: str) -> None:
        placed: set[int] = set()
        self.sleep(0.5)                            # (the reply that says it has begun is heard first)
        try:
            for row, line in zip(rows, self.now["items"]):
                if self.halt.is_set():
                    line["state"] = "stopped"
                    continue
                line["state"] = "opening"
                self._tell(chat, f"{row['name']}{', ' + line['where'] if line['where'] else ''}.")
                try:
                    line["state"], line["note"] = self._one(row, placed)
                except Exception as problem:  # noqa: BLE001 - one thing that fails never keeps the rest from opening
                    line["state"], line["note"] = "failed", str(problem)[:200] if isinstance(problem, ValueError) else f"{row['name']} did not open."
                self._tell(chat)
        finally:
            self.now["live"] = False
            self._tell(chat, self._ending())

    def _ending(self) -> str:
        lines = self.now["items"]
        if any(line["state"] == "stopped" for line in lines):
            return "Stopped."
        bad = [line["note"] for line in lines if line["note"]]
        return "Everything is ready." if not bad else ("The rest is ready. " if len(bad) < len(lines) else "") + " ".join(bad[:3])

    def _window(self, row: dict, rows: list[dict]) -> dict | None:
        if row["kind"] == "app":
            return arrange.app_window(row["name"], rows, browsers=True)
        if row["kind"] == "playlist":
            return arrange.app_window("Spotify", rows)
        if row["kind"] == "project":
            return arrange.folder_window(Path(self.cfg.projects[row["target"]].path).name, rows)
        return arrange.site_window(row["name"], rows)

    def _one(self, row: dict, placed: set[int]) -> tuple[str, str]:
        """Open one thing (or find it open) and put it in its place. Returns (its state, what went wrong in a sentence)."""
        name, before = row["name"], arrange.listed(self.win())
        there = self._window(row, before)
        if not there or row["kind"] == "playlist":            # (a playlist is opened inside Spotify, open or not)
            if self.start_one(row) is False:
                return "missing", f"{name} is not installed on this computer."
        found = there or self._wait_for(row, {w["handle"] for w in before})
        if self.halt.is_set() and not found:                  # (told to stop while it was opening: it may be up by now all the same)
            return ("up" if self._window(row, arrange.listed(self.win())) else "stopped"), ""
        if not found:
            return "failed", f"{name} did not open in time."
        handle = found["handle"]
        if handle in placed:
            return "up", ""                                   # a second page in a browser window that has its place already
        placed.add(handle)
        screen = self._screen(row, handle)
        moved = row["place"] == "any" and not row["screen"] or bool(screen and self.put(handle, row["place"], screen))
        if row["place"] != "behind":
            self.win().focus(handle)
        if not moved:
            return "loose", f"{name} is open, but it would not go {WHERE[row['place']] or 'to that screen'}."
        return ("there" if there else "up"), ""

    def _screen(self, row: dict, handle: int) -> dict | None:
        from jcc import screens
        found = self.screens()
        chosen = next((s for s in found if s["number"] == row["screen"]), None) if row["screen"] else None
        return chosen or (screens.of_window(handle, found) if self._screens is None else found[0] if found else None)

    def _wait_for(self, row: dict, before: set[int]) -> dict | None:
        """The window it opens. A splash screen is not it: the same window has to be there twice, half a second apart."""
        began, last = self.clock(), 0
        while self.clock() - began < OPENS_WITHIN and not self.halt.is_set():
            self.sleep(0.5)
            rows = arrange.listed(self.win())
            found = self._window(row, rows)
            if not found and (row["kind"] == "site" or self.clock() - began > ANY_WINDOW_AFTER):
                fresh = [w for w in rows if w["handle"] not in before and not w["own"]]
                front = self.win().foreground()
                found = fresh[0] if fresh else next((w for w in rows if row["kind"] == "site" and w["browser"] and w["handle"] == front), None)
            if found and found["handle"] == last:
                return found
            last = found["handle"] if found else 0
        return None

    def _start(self, row: dict):
        """Open it. False when it is not on this computer."""
        from jcc import quick
        if row["kind"] == "site":
            webbrowser.open(_site(row["target"]))
        elif row["kind"] == "project":
            folder = Path(self.cfg.projects[row["target"]].path)
            if not folder.is_dir():
                raise ReadyError(f"The folder of {row['name']} is not there any more.")
            system.open_path(folder)
        elif row["kind"] == "playlist":
            if not self.apps.find("spotify"):
                return False
            arrange.open_playlist(_playlist(row["target"]))
        else:
            found = self.apps.find(row["name"].lower())
            if not found:
                return False
            quick.launch(found[1])
        return True
