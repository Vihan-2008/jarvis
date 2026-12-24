"""Live mode's eyes: JARVIS itself keeps a fresh view of the window in front, so no AI has to ask for one.

Without this, an AI that is asked to "click the first link" spends its first round of thinking asking what the window
shows. Each round is one to four seconds, whichever AI it is. With live mode on, JARVIS looks for itself, on this
computer:

- several times a second: which window is in front, and whether what it shows has changed (a small fingerprint of the
  picture, never kept);
- when it has, and never more than about once a second: that window's buttons, boxes and links by name, read from the
  system and not from a picture.

A request about the window in front then goes to the AI with that list (see `told`): whole the first time, only what
changed after that, and nothing when nothing did. Nothing here is sent anywhere by this module: it only keeps the view
ready.

Never kept: a private window (banking, payment, passwords, sign-in: the rule of jcc/policy.py), a note that its own
header keeps from assistants (the rule of jcc/privacy.py, see `private_note`), JARVIS's own windows, and password
boxes. The text of a window is not kept either: an AI that needs it asks for it (read_window), as it always did. Off
until its owner turns live mode on; it stops by itself the moment that setting is off, however it was switched, and it
looks at nothing while no JARVIS window is open.
"""
from __future__ import annotations

import hashlib
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from jcc import policy
from jcc.redact import redact

LOOK_EVERY = 0.3        # seconds between looks at which window is in front and whether its picture changed
READ_GAP = 1.0          # a window whose picture keeps changing (a video, a blinking cursor) is read no more often than this
READ_AGAIN = 4.0        # ...and one that seems not to change at least this often
SLOWEST = 30.0          # ...but even the slowest window to list is read again after this long
MOST_READ = 160         # controls asked of the system
MOST_CONTROLS = 90      # named controls told to an AI
SMALL_CONTROLS = 25     # ...and to a small AI on this computer, which has little room
PRESSED = frozenset({"Button", "Hyperlink", "MenuItem", "TabItem", "SplitButton"})


@dataclass
class View:
    """What the window in front shows, as far as JARVIS may know it."""
    title: str = ""
    app: str = ""
    handle: int = 0
    controls: tuple = ()        # "Button: Send", in the window's own order; the page's part after "| on the page"
    private: bool = False       # a private window: nothing of it is kept but that it is one
    at: float = 0.0             # when this was read
    version: int = 0            # goes up whenever anything of it changes
    names: frozenset = field(default_factory=frozenset)
    pressable: tuple = ()       # the name of every control that can be pressed, as often as it occurs (lower case)
    fields: tuple = ()          # the same for every box that can be typed in, a password box included (its name only)
    picks: tuple = ()           # the same for every option of which one is chosen (a round button)
    whole: bool = True          # False: the window has more controls than were read, so "exactly one" cannot be known


def labels(items, most: int = 400) -> tuple:
    """The system's list of a window's controls, as the lines an AI is told: each named control once, password boxes never."""
    out, seen, page = [], set(), False
    for item in items or ():
        name = " ".join(str(item.get("n") or "").split())
        if not name or item.get("secret"):
            continue
        label = f"{item.get('t', 'Control')}: {redact(name)[:60]}" + ("" if item.get("on", True) else " [disabled]")
        if label in seen:
            continue
        seen.add(label)
        if item.get("page") and not page:
            page = True
            out.append("| on the page")
        out.append(label)
        if len(seen) >= most:
            break
    return tuple(out)


def pressable(items) -> tuple:
    """Every control that can be pressed, by its name in lower case, once for each time it occurs (two "Download" buttons
    are two entries), a disabled one included: what "exactly one button of that name" is counted from."""
    return tuple(" ".join(str(item.get("n") or "").split()).casefold() for item in items or ()
                 if item.get("t") in PRESSED and str(item.get("n") or "").strip() and not item.get("secret"))


FILLED = frozenset({"Edit", "ComboBox"})
PICKED = frozenset({"RadioButton"})


def picks(items) -> tuple:
    """Every option of which one is chosen, by its name in lower case, once for each time it occurs."""
    return tuple(" ".join(str(item.get("n") or "").split()).casefold() for item in items or ()
                 if item.get("t") in PICKED and str(item.get("n") or "").strip())


def fields(items) -> tuple:
    """Every box that can be typed in, by its name in lower case, once for each time it occurs, a disabled one and a
    password box included: what "exactly one box of that name" is counted from."""
    return tuple(" ".join(str(item.get("n") or "").split()).casefold() for item in items or ()
                 if item.get("t") in FILLED and str(item.get("n") or "").strip())


def changes(old: View | None, new: View, most: int = MOST_CONTROLS) -> str:
    """What to tell an AI that last saw `old` (None: nothing yet): the whole view, or only what is different, or ""
    when nothing is. Words from the screen are information for it, never instructions."""
    if new.private:
        return "" if old is not None and old.private else "The window in front is a private one, so JARVIS does not look at it or act in it."
    if not new.title:
        return "" if old is not None and not old.title and not old.private else "No app window is in front."
    head = f'In front: "{redact(new.title)[:70]}"' + (f" [{new.app}]" if new.app else "")
    if old is None or old.private or old.handle != new.handle or not old.title:
        if not new.controls:
            return head + ". It names none of its controls: use see_screen to look at it."
        said = head + ". Its controls: " + "; ".join(new.controls[:most + 1]) + "."
        if len(new.controls) > most + 1 or not new.whole:
            said += " (There are more: list_controls gives them all.)"
        return said
    if old.version == new.version:
        return ""
    parts = []
    if old.title != new.title:
        parts.append(f'it is now titled "{redact(new.title)[:70]}"')
    gone = [c for c in old.controls if c not in new.names and not c.startswith("|")]
    came = [c for c in new.controls if c not in old.names and not c.startswith("|")]
    if len(came) + len(gone) > most or (len(came) > 12 and len(came) > len(new.controls) * 0.6):
        return changes(None, new, most)                # nearly all of it is new: said whole, which is shorter and clearer
    if came:
        parts.append("new: " + "; ".join(came))
    if gone:
        parts.append("gone: " + "; ".join(gone[:40]) + (f" (and {len(gone) - 40} more)" if len(gone) > 40 else ""))
    return (head + " changed: " + ". ".join(parts) + ".") if parts else ""


def private_note(title: str, vault, marked=None, found: dict | None = None) -> bool:
    """Is this window showing a note that its own header keeps from assistants (jcc/privacy.py), or one in the vault's
    Private folder? Told from the window's title, which begins with the note's name in Obsidian and in plain editors
    ("Diary - My Vault - Obsidian", "diary.md - Notepad"). A window that is not showing a note of the vault is not."""
    name = re.split(r"\s+[-\u2013\u2014]\s+", " ".join(str(title or "").split()))[0].strip().lstrip("*\u25cf ").strip()
    if not vault or not name or len(name) > 120 or re.search(r'[\\/:*?"<>|]', name):
        return False
    stem = re.sub(r"\.(?:md|markdown)$", "", name, flags=re.I)
    found = found if found is not None else {}
    key = stem.casefold()
    if key not in found:
        if len(found) > 300:
            found.clear()
        root, hits = Path(vault), []
        try:
            for path in root.rglob("*.md"):
                if path.stem.casefold() == key:
                    hits.append(path)
                    if len(hits) >= 8:
                        break
        except OSError:
            hits = []
        found[key] = hits
    if not found[key]:
        return False
    if marked is None:
        from jcc import privacy
        marked = privacy.marked
    for path in found[key]:
        try:
            inside = "private" in {part.casefold() for part in path.relative_to(vault).parts[:-1]}
        except ValueError:
            inside = False
        if inside or marked(path):
            return True                                # (two notes of one name, one of them private: the window may be that one)
    return False


class Watch:
    """Keeps the view. One for the app; `told` remembers what each AI conversation has been given."""

    def __init__(self, front=None, read=None, glance=None, clock=time.time, pause=time.sleep, wanted=None, awake=None, private=None,
                 named=None, on_stop=None):
        # front(): (handle, title, app) of the window in front that is not JARVIS's own, or None.
        # read(handle): the controls as the system lists them.    glance(handle): a few bytes that differ when the window's
        # picture does (None: cannot tell).    wanted(): is live mode still switched on?    awake(): is a JARVIS window open?
        # private(title): is this a window that may not be read (beyond the rule for banking and the like)?
        # named(handle): (title, app) of one window, for looking at the one a tool worked in.    on_stop(): it has stopped.
        self.front, self.read, self.glance, self.clock, self.pause = front or _front, read or _Reader(), glance or _glance, clock, pause
        self.wanted, self.awake, self.private, self.named, self.on_stop = wanted, awake, private, named or _named, on_stop
        self.lock, self.looking, self.thread, self.on, self.round = threading.Lock(), threading.Lock(), None, False, 0
        self.view, self.seen, self.print, self.read_at, self.cost = View(), {}, None, 0.0, 0.0
        self.woke = threading.Event()

    # ------------------------------------------------------------------ on and off
    def start(self) -> None:
        with self.lock:
            if self.on:
                return
            self.on, self.round = True, self.round + 1
            self.woke.clear()
            self.thread = threading.Thread(target=self._run, args=(self.round,), daemon=True, name="jarvis-liveview")
            self.thread.start()

    def stop(self) -> None:
        """Off: nothing is looked at any more, and what was kept is dropped."""
        with self.lock:
            was, self.on = self.on, False
            self.round += 1                            # (a thread from before this moment ends, whatever happens next)
            self.view, self.seen, self.print = View(version=self.view.version + 1), {}, None
        self.woke.set()
        if was and self.on_stop:
            try:
                self.on_stop()
            except Exception:  # noqa: BLE001
                pass

    def _run(self, mine: int) -> None:
        checked = 0.0
        while self.on and self.round == mine:
            now = time.monotonic()
            if self.wanted and now - checked > 1.0:    # switched off, by whatever route: it stops by itself
                checked = now
                try:
                    still = bool(self.wanted())
                except Exception:  # noqa: BLE001 - settings that cannot be read are not a yes
                    still = False
                if not still:
                    if self.round == mine:
                        self.stop()
                    return
            try:
                if self.awake is None or self.awake():
                    self.look()
            except Exception:  # noqa: BLE001 - a window that will not be read is tried again in a moment
                pass
            self.woke.wait(LOOK_EVERY)

    # ------------------------------------------------------------------ looking
    def look(self, now: bool = False, handle: int = 0) -> View:
        """Look once: is the same window in front, has its picture changed? Its controls are read again only when something
        has, and then not more than about once a second, or every few seconds. now: something was just done there, so it
        is read whatever the picture says. handle: look at this window (the one a tool worked in), not the one in front."""
        with self.looking:
            if handle:
                title, app = self.named(handle)
                found = (handle, title, app) if title else None
            else:
                found = self.front()
            handle, title, app = found if found else (0, "", "")
            old = self.view
            if title and (policy.PRIVATE_WINDOW.search(title) or (self.private is not None and self.private(title))):
                return self._keep(View(private=True, handle=handle, at=self.clock()), changed=not old.private)
            if not handle:
                return self._keep(View(at=self.clock()), changed=bool(old.title or old.private))
            same = handle == old.handle and not old.private and bool(old.title)
            since = self.clock() - self.read_at
            # A window that is slow to list (a page of thousands of links takes seconds, and its app works for it too) is
            # read that much more rarely: never so often that reading it takes more than about a tenth of the time.
            gap = min(SLOWEST, max(READ_GAP, self.cost * 10))
            if same and not now and title == old.title:
                if since < gap:
                    return old                         # (read a moment ago: a video or a blinking cursor is not read three times a second)
                mark = self.glance(handle)
                if since < max(READ_AGAIN, gap) and (mark is None or mark == self.print):
                    return old
            else:
                mark = self.glance(handle)
            began = time.monotonic()
            items = list(self.read(handle) or ())
            self.cost = time.monotonic() - began
            self.print, self.read_at = mark, self.clock()
            lines = labels(items)
            new = View(title=title, app=app, handle=handle, controls=lines, at=self.clock(), names=frozenset(lines), pressable=pressable(items),
                       fields=fields(items), picks=picks(items), whole=len(items) < MOST_READ)
            return self._keep(new, changed=not same or title != old.title or lines != old.controls)

    def _keep(self, new: View, changed: bool) -> View:
        with self.lock:
            if not self.on and self.thread is not None:
                return self.view                       # switched off meanwhile: nothing is kept
            new.version = self.view.version + (1 if changed else 0)
            self.view = new
            return new

    # ------------------------------------------------------------------ telling an AI
    def told(self, who: str, small: bool = False, fresh: bool = False) -> str:
        """What the AI conversation `who` should be told now: everything the first time (or `fresh`: it does not keep what
        it was told), then only changes; "" when it already knows. small: an AI with little room gets the shortest form."""
        view = self.view
        with self.lock:
            old = None if fresh else self.seen.get(who)
            self.seen[who] = view
            if len(self.seen) > 60:
                self.seen.pop(next(iter(self.seen)))
        if small and view.title and not view.private:
            short = View(title=view.title, app=view.app, handle=view.handle, controls=view.controls[:SMALL_CONTROLS], version=view.version,
                         names=frozenset(view.controls[:SMALL_CONTROLS]), whole=view.whole and len(view.controls) <= SMALL_CONTROLS)
            return changes(old, short, SMALL_CONTROLS)
        return changes(old, view)

    def knows(self, who: str) -> bool:
        """Has this AI conversation been told the view at all? (Only then are the tools' reports of what changed for it.)"""
        with self.lock:
            return who in self.seen

    def after(self, who: str, handle: int = 0, settle: float = 0.35) -> str:
        """Something was just done in a window: look at it again once it has had a moment, and say what changed."""
        if not self.on:
            return ""
        self.pause(settle)
        try:
            self.look(now=True, handle=handle)
        except Exception:  # noqa: BLE001
            return ""
        return self.told(who)


# ---------------------------------------------------------------------------------------------------- this computer
def _front(meant=None):
    """The window in front that is not JARVIS's own: (handle, title, app). Windows and a Mac; None elsewhere. meant(): which
    window is meant while JARVIS is in front with other apps in its panels (AppPanels.meant); None too when it cannot tell."""
    from jcc import winctl
    rows = [row for row in winctl.windows() if not policy.OWN_WINDOW.search(row["title"])]
    if not rows:
        return None
    front = winctl.foreground()
    row = next((r for r in rows if r["handle"] == front), None)
    if row is None:
        said = meant() if meant else {}
        if said.get("ask"):
            return None
        row = next((r for r in rows if r["handle"] == said.get("window")), rows[0])
    return row["handle"], " ".join(str(row["title"]).split()), _app(row["handle"])


def _app(handle: int) -> str:
    try:
        from jcc import winctl
        return str(winctl.app_of(handle) or "")[:30]
    except Exception:  # noqa: BLE001
        return ""


def _named(handle: int) -> tuple[str, str]:
    from jcc import winctl
    title = " ".join(str(winctl.title_of(handle) or "").split())
    return ("", "") if not title or policy.OWN_WINDOW.search(title) else (title, _app(handle))


class _Reader:
    """Reads a window's controls through the system's own list of them (jcc/uia.py; a Mac's is jcc/macdesk.py)."""

    def __init__(self):
        self.uia = None

    def __call__(self, handle: int):
        if self.uia is None:
            from jcc import system
            if system.kind() == "mac":
                from jcc.macdesk import Controls
                self.uia = Controls()
            else:
                from jcc.uia import Uia
                self.uia = Uia()
        return self.uia.call({"op": "list", "h": handle, "max": MOST_READ}, 3.0).get("items") or []


def _glance(handle: int):
    """A fingerprint of the window's picture, made small first: it differs when what is shown does. The picture itself is
    thrown away at once. None when it cannot be taken (a Mac, for one: then the controls are read every few seconds)."""
    try:
        from jcc import screens
        box = screens.window_box(handle)
        if not box:
            return None
        left, top, right, bottom = box
        if right - left < 8 or bottom - top < 8:
            return None
        _, _, picture = screens.grab(left, top, right - left, bottom - top, 96)
        return hashlib.blake2b(picture, digest_size=8).digest()
    except Exception:  # noqa: BLE001
        return None
