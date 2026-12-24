"""What JARVIS shows on the screen while it works in other apps, and how its owner takes the screen back.

Three things are drawn, each in a small window of its own that floats above everything, lets every click through to
whatever is underneath, never takes the keyboard, is not in the list of windows and is left out of the pictures JARVIS
takes of the screen:
- a line at the bottom of the screen that says what JARVIS is doing this moment, and that Esc pressed twice stops it
  (it stands at the top while JARVIS clicks or points where it would be);
- a ring that opens where it clicks, so the click can be followed;
- a ring round a button or box with a short note beside it, for "where is that?" and "show me how" (the point_at tool).
  It goes away when its owner clicks it or presses Esc twice, when it is cleared, or after half a minute.

While that line shows, pressing Esc twice within a second stops JARVIS (the same stop as Ctrl+Alt+Backspace). Only real
presses count: an Esc that JARVIS presses itself is not one, and the key is never taken away from the app in front.

The parts that decide (where a note goes, when two presses are a stop, whether the owner's hand is on the mouse) are
plain Python and run on every system. The drawing runs in a thread of the tools helper (jcc/voice_tools.py), which
starts it when there is something to show and lets it end when there is not. On Windows it draws with GDI+ through
ctypes; on a Mac a small program of JARVIS's own draws what that thread tells it to (installer/mac/marks.swift).
"""
from __future__ import annotations

import contextlib
import ctypes
import json
import os
import queue
import subprocess
import threading
import time
from pathlib import Path

from jcc import system

MARK_SECONDS = 30.0        # how long a "here it is" mark stays if nobody clicks it
AWAY_SECONDS, BACK_SECONDS = 0.12, 0.16      # the line fading out of one place and in at the other
TAP_SECONDS = 0.55         # how long the ring of a click takes to open and fade
REST_SECONDS = 1.2         # how long the line stays once the request is finished
QUIET_SECONDS = 90.0       # with no word from the tools for this long, the line goes whatever else is known
MOST_MARKS = 6
VIOLET, CYAN, CORAL = 0xFF8F80FF, 0xFF5AD1E6, 0xFFFF9E7A
PANEL, EDGE, INK, MUTED, SHADE = 0xF214141C, 0x55FFFFFF, 0xFFF4F4F8, 0xFFB0B0C0, 0x9914141C


# ---------------------------------------------------------------------------------------------------- deciding
class EscTwice:
    """Two real presses of Esc within a second mean stop."""

    def __init__(self, within: float = 1.0):
        self.within, self.last, self.down, self.own_until = within, 0.0, False, 0.0

    def own(self, now: float, seconds: float = 0.7) -> None:
        """JARVIS is about to press keys itself: an Esc among them is not the owner's."""
        self.own_until, self.last = now + seconds, 0.0

    def feed(self, down: bool, now: float) -> bool:
        """Told whether Esc is held this moment; True the moment the second press of a pair lands."""
        pressed, self.down = down and not self.down, down
        if not pressed:
            return False
        if now < self.own_until:
            self.last = 0.0
            return False
        if self.last and now - self.last <= self.within:
            self.last = 0.0
            return True
        self.last = now
        return False


class Hands:
    """Is the owner using the mouse this moment? JARVIS waits for them rather than pulling the pointer away."""

    def __init__(self, position=None, held=None, clock=time.monotonic, pause=time.sleep):
        self.position, self.held, self.clock, self.pause = position or _pointer, held or _buttons_held, clock, pause

    def busy(self) -> bool:
        if self.held():
            return True
        first = self.position()
        self.pause(0.04)
        second = self.position()
        return abs(first[0] - second[0]) + abs(first[1] - second[1]) >= 3

    def wait(self, most: float = 6.0, still: float = 0.45) -> str:
        """"" when the mouse is free; "waited" when it was in use and then let go; "busy" when it stayed in use."""
        if not self.busy():
            return ""
        end, since = self.clock() + most, None
        while self.clock() < end:
            if self.busy():
                since = None
            else:
                since = self.clock() if since is None else since
                if self.clock() - since >= still:
                    return "waited"
            self.pause(0.05)
        return "busy"


def _pointer() -> tuple[int, int]:
    if system.kind() == "mac":
        from jcc import macax
        x, y = macax.mac().pointer()
        return round(x), round(y)
    if os.name != "nt":
        return 0, 0
    from ctypes import wintypes
    from jcc import screens
    point = wintypes.POINT()
    with screens.physical():
        ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
    return point.x, point.y


def _buttons_held() -> bool:
    if system.kind() == "mac":
        from jcc import macax
        return any(macax.mac().button_down(button) for button in (0, 1, 2))
    if os.name != "nt":
        return False
    state = ctypes.windll.user32.GetAsyncKeyState
    return any(state(code) & 0x8000 for code in (0x01, 0x02, 0x04))


def ring_box(box, pad: float, least: float) -> tuple[int, int, int, int]:
    """The ring round a control: the control's own box, a little larger, and never smaller than `least` either way."""
    left, top, wide, high = (float(value) for value in box)
    wide, high = max(wide, 1.0), max(high, 1.0)
    grow_w, grow_h = max(pad, (least - wide) / 2), max(pad, (least - high) / 2)
    return round(left - grow_w), round(top - grow_h), round(wide + 2 * grow_w), round(high + 2 * grow_h)


def eye_place(area, wide: int, high: int, scale: float, own=()) -> tuple[int, int]:
    """Where live mode's sign goes on a screen: top centre. When one of JARVIS's own windows is under that spot (its top
    buttons are there when the window sits at the top of the screen), the sign goes to the bottom centre instead, clear
    of the taskbar. own: the boxes of JARVIS's windows, as (left, top, right, bottom)."""
    x, y = round((area[0] + area[2] - wide) / 2), round(area[1] + 10 * scale)
    for left, top, right, bottom in own or ():
        if left < x + wide and right > x and top < y + high + 6 * scale and bottom > y:
            return x, round(area[3] - high - 64 * scale)
    return x, y


def own_boxes() -> list:
    """Where JARVIS's own windows are (the app's window, or the page in a browser), for eye_place. [] when that cannot be told."""
    try:
        from jcc import screens, winctl
        rows = [row for row in winctl.windows() if str(row.get("title") or "").startswith("JARVIS \u00b7 Workspace")]
        return [box for box in (screens.window_box(row["handle"]) for row in rows[:4]) if box]
    except Exception:  # noqa: BLE001 - the sign is shown wherever it can be
        return []


def note_place(ring, size, area, gap: float, avoid=()) -> tuple[int, int]:
    """Where a note goes beside its ring: under it, else over it, else to its right, else to its left. It is always wholly
    on the screen (`area`: left, top, right, bottom), beside what it points at and not on it whenever there is room, and
    not on another mark (`avoid`: rectangles as left, top, width, height) when one of those places is free of them."""
    left, top, wide, high = ring
    note_w, note_h = size
    a_left, a_top, a_right, a_bottom = area

    def within(value, low, high_):
        return round(min(max(value, low), max(low, high_)))

    centred, level = left + (wide - note_w) / 2, top + (high - note_h) / 2
    across, down = (a_left, a_right - note_w), (a_top, a_bottom - note_h)
    spots = []
    if top + high + gap + note_h <= a_bottom:
        spots.append((within(centred, *across), within(top + high + gap, *down)))
    if top - gap - note_h >= a_top:
        spots.append((within(centred, *across), within(top - gap - note_h, *down)))
    if left + wide + gap + note_w <= a_right:
        spots.append((within(left + wide + gap, *across), within(level, *down)))
    if left - gap - note_w >= a_left:
        spots.append((within(left - gap - note_w, *across), within(level, *down)))
    for x, y in spots:
        if not any(x < o_left + o_wide and o_left < x + note_w and y < o_top + o_high and o_top < y + note_h for o_left, o_top, o_wide, o_high in avoid):
            return x, y
    return spots[0] if spots else (within(centred, *across), within(top + high + gap, *down))


def stem_place(ring, note, inset: float) -> tuple[float, float, float, float] | None:
    """The short line that ties a note to its ring (left, top, width, height; one of the last two is 0), or None when the
    two do not face each other. It stands at the middle of the stretch they share, `inset` in from the ends of both."""
    r_left, r_top, r_wide, r_high = ring
    n_left, n_top, n_wide, n_high = note
    across = max(r_left, n_left) + inset, min(r_left + r_wide, n_left + n_wide) - inset
    down = max(r_top, n_top) + inset, min(r_top + r_high, n_top + n_high) - inset
    if across[0] <= across[1]:
        x = sum(across) / 2
        if n_top > r_top + r_high:
            return x, r_top + r_high, 0, n_top - r_top - r_high
        if r_top > n_top + n_high:
            return x, n_top + n_high, 0, r_top - n_top - n_high
    if down[0] <= down[1]:
        y = sum(down) / 2
        if n_left > r_left + r_wide:
            return r_left + r_wide, y, n_left - r_left - r_wide, 0
        if r_left > n_left + n_wide:
            return n_left + n_wide, y, r_left - n_left - n_wide, 0
    return None


def close_to(one, other, gap: float) -> bool:
    """Do these two rectangles (left, top, width, height) touch, or come within `gap` of it?"""
    return one[0] - gap <= other[0] + other[2] and other[0] <= one[0] + one[2] + gap and \
        one[1] - gap <= other[1] + other[3] and other[1] <= one[1] + one[3] + gap


class Berth:
    """Which of its two places the line stands in: the bottom of the screen, or the top while JARVIS works at the bottom."""

    def __init__(self, rest: float = 2.0):
        self.rest, self.up, self.busy_at = rest, False, float("-inf")

    def choose(self, low, high, gap: float, marks, now: float, tap=None, told: bool = False) -> bool:
        """True for the top. `low` and `high`: the line's rectangle in each place. `marks`: what is marked on the screen.
        `tap`: a click landing this moment. `told`: the tools have just said what they do next, when it may come back down."""
        taps = [(*tap, 0, 0)] if tap else []
        if any(close_to(low, box, gap) for box in [*marks, *taps]):
            self.busy_at = now
        low_free = now - self.busy_at >= self.rest
        high_free = not any(close_to(high, box, gap) for box in [*marks, *taps])
        if not self.up:
            self.up = self.busy_at == now and high_free        # (with both places in use it stays where it is)
        elif low_free and (told or not high_free):
            self.up = False
        return self.up


def crossing(age: float) -> tuple[bool, float]:
    """The line changing places, `age` seconds in: has it left the old place, and how strong is it? It fades, never slides."""
    return (False, max(0.0, 1 - age / AWAY_SECONDS)) if age < AWAY_SECONDS else (True, min(1.0, (age - AWAY_SECONDS) / BACK_SECONDS))


def still_tap(age: float) -> float:
    """How strong the ring of a click is where Windows' animations are off: there at once, then gone, and never moving."""
    return 1.0 if age < 0.35 else max(0.0, 1 - (age - 0.35) / 0.2)


def ripple(part: float) -> tuple[float, float]:
    """The ring of a click, `part` of the way through (0 to 1): how far it has opened (0 to 1) and how strong it is (1 to 0)."""
    part = min(1.0, max(0.0, part))
    # (it stays at full strength for the first part, so the eye has time to find it, and fades after)
    return 1 - (1 - part) ** 3, 1.0 if part < 0.45 else ((1 - part) / 0.55) ** 1.6


def short(text, most: int = 60) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= most else text[:most - 1].rstrip() + "…"


# ---------------------------------------------------------------------------------------------------- what the tools say
class Screen:
    """What the tools tell the screen. This one shows nothing (Linux, tests, the Computer panel); Live draws."""

    live = False

    def status(self, text: str, at=None) -> None:
        """What JARVIS is doing now, in a few words. `at`: a true position on the desktop, to choose the screen."""

    def tap(self, x, y) -> None:
        """It clicks here (a true position on the desktop)."""

    def point(self, box, note: str = "") -> None:
        """Mark this rectangle of the desktop (left, top, width, height in true pixels) with a note."""

    def clear(self) -> None:
        """Take the marks away."""

    def own_keys(self) -> None:
        """JARVIS is about to press keys itself."""

    def watching(self, on: bool) -> None:
        """Live mode is on (or off again): a small sign at the top of the screen says so for as long as it is."""

    def unseen(self):
        """While inside: nothing of this is on the screen, so a picture of the screen shows only the owner's own things."""
        return contextlib.nullcontext()

    def close(self) -> None:
        pass


class Live(Screen):
    """The real thing, on Windows and a Mac. Every call returns at once and none can fail the tool that made it."""

    live = True

    def __init__(self, on_stop=None, alive=None, quiet=None, seen: bool | None = None):
        # on_stop: called when Esc is pressed twice. alive: is the request the tools last worked on still running?
        # quiet: True when the owner switched the line and the click rings off (marks they asked for still show).
        # seen: leave the windows in pictures of the screen (only for looking at them while developing).
        self.on_stop, self.alive, self.quiet = on_stop, alive, quiet or (lambda: False)
        self.seen = os.environ.get("JCC_OVERLAY_SEEN") == "1" if seen is None else seen
        self.jobs: queue.Queue = queue.Queue()
        # (a Mac has no dependable way to leave a window out of pictures: there they are hidden while one is taken)
        self.lock, self.thread, self.excluded, self.hold = threading.Lock(), None, system.kind() != "mac", 0.0

    def _send(self, *job) -> None:
        if not can_draw():
            return
        with self.lock:
            self.jobs.put(job)
            if self.thread is None:
                self.thread = threading.Thread(target=self._run, daemon=True, name="jarvis-overlay")
                self.thread.start()

    def status(self, text: str, at=None) -> None:
        self._send("status", "" if self._quiet() else short(text), at)

    def tap(self, x, y) -> None:
        if not self._quiet():
            self._send("tap", int(x), int(y))

    def point(self, box, note: str = "") -> None:
        self._send("point", tuple(int(value) for value in box), short(note, 90))

    def clear(self) -> None:
        self._send("clear")

    def own_keys(self) -> None:
        self._send("own")

    def watching(self, on: bool) -> None:
        if on or self.thread is not None:
            self._send("eye", bool(on))

    def _quiet(self) -> bool:
        try:
            return bool(self.quiet())
        except Exception:  # noqa: BLE001 - a setting that cannot be read never stops a tool
            return False

    @contextlib.contextmanager
    def unseen(self):
        # Windows leaves these windows out of pictures by itself (see _Sprite). Where it cannot (an older Windows),
        # and on a Mac, they are hidden for the moment the picture is taken.
        hide = not self.excluded and not self.seen and self.thread is not None
        if hide:
            done = threading.Event()
            self._send("hide", done)
            done.wait(0.4)
        try:
            yield
        finally:
            if hide:
                self._send("show")

    def close(self) -> None:
        thread = self.thread
        if thread is not None:
            # (Stopping a request ends the tools helper too: "Stopped" stays long enough to be read first.)
            time.sleep(max(0.0, min(1.5, self.hold - time.monotonic())))
            self._send("close")
            thread.join(0.5)

    # ------------------------------------------------------------------ the thread that draws
    def _run(self) -> None:
        try:
            _Stage(self).run()
        except Exception:  # noqa: BLE001 - drawing is a nicety: if Windows will not have it, the tools carry on without
            pass
        finally:
            with self.lock:
                mine = self.thread is threading.current_thread()      # (it may have ended by itself, and another begun)
                if mine:
                    self.thread = None
                while mine and not self.jobs.empty():                  # (what was asked while it was ending is not kept for later)
                    try:
                        job = self.jobs.get_nowait()
                    except queue.Empty:
                        break
                    if job[0] == "hide":
                        job[1].set()


# ---------------------------------------------------------------------------------------------------- the system underneath
def helper() -> str | None:
    """The program that draws on a Mac (installer/mac/marks.swift, built when JARVIS is installed), if it is there."""
    named = os.environ.get("JCC_MARKS_HELPER")
    for place in ([Path(named)] if named else []) + [Path(__file__).resolve().parent.parent / "bin" / "jarvis-marks"]:
        if place.is_file() and os.access(place, os.X_OK):
            return str(place)
    return None


def can_draw() -> bool:
    if system.kind() == "mac":
        return helper() is not None and _Mac.failed < 3
    return os.name == "nt"


def _screen():
    return _Mac() if system.kind() == "mac" else _Windows()


# ---------------------------------------------------------------------------------------------------- a Mac
class _Mac:
    """What _Windows is on Windows: the same calls, drawn by the helper program. Places are the Mac's points."""

    failed = 0                     # how often the helper would not start, or ended by itself: after three times it is left alone
    KEYS = {0x1B: 53}              # Windows' number for a key, and the Mac's (Esc)

    def __init__(self, start=None, mac=None):
        if mac is None:
            from jcc import macax
            mac = macax.mac()
        self.mac, self.reduced, self.count, self.answers, self.lock = mac, False, 0, {}, threading.Condition()
        self.sizes, self.ended = {}, False
        try:
            self.proc = (start or subprocess.Popen)([helper() or ""], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                                    encoding="utf-8", bufsize=1)
        except OSError:
            _Mac.failed += 1
            raise
        threading.Thread(target=self._read, daemon=True, name="jarvis-marks").start()
        self.scratch = _Drawn(self, 4, 4, window=False)
        self.scratch.close = self._finish                      # (the last thing the stage closes)

    def _read(self) -> None:
        try:
            for line in self.proc.stdout:
                try:
                    told = json.loads(line)
                except ValueError:
                    continue
                with self.lock:
                    if "still" in told:
                        self.reduced = told["still"] is True
                    if "n" in told:
                        self.answers[told["n"]] = told
                    self.lock.notify_all()
        except (OSError, ValueError):
            pass
        with self.lock:
            self.ended = True
            self.lock.notify_all()

    def say(self, **told) -> None:
        try:
            self.proc.stdin.write(json.dumps(told, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            self.ended = True

    def ask(self, seconds: float = 1.0, **told) -> dict | None:
        """Tell the helper something it answers; None when it does not in time."""
        self.count += 1
        number, end = self.count, time.monotonic() + seconds
        self.say(n=number, **told)
        with self.lock:
            while number not in self.answers and not self.ended and time.monotonic() < end:
                self.lock.wait(max(0.01, end - time.monotonic()))
            return self.answers.pop(number, None)

    def _finish(self) -> None:
        try:
            self.proc.stdin.close()                            # (it ends when its input does)
            self.proc.wait(1.0)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            self.proc.kill()

    def sprite(self, wide, high, window: bool = True, seen: bool = False):
        return _Drawn(self, wide, high, window)

    def settle(self) -> None:
        """Wait until what was asked for is really on, or off, the screen."""
        self.ask(0.35, op="sync")

    def pump(self) -> None:
        if self.ended:
            _Mac.failed += 1
            raise OSError("the program that draws has ended")

    def screen_at(self, x, y) -> tuple[tuple[int, int, int, int], float]:
        from jcc import macdesk
        screens = macdesk.raw_screens(self.mac)
        if not screens:
            return (0, 25, 1280, 800), 1.0

        def away(s):
            return max(s["left"] - x, 0, x - s["left"] - s["width"]) + max(s["top"] - y, 0, y - s["top"] - s["height"])
        left, top, right, bottom = min(screens, key=away)["work"]
        return (left, top, right, bottom - 40), 1.0            # (room for the Dock, or for one that hides itself, less than all of it)

    def front_point(self) -> tuple[int, int]:
        try:
            pid = self.mac.front_pid()
            box = next((row["box"] for row in self.mac.rows() if row["pid"] == pid), None)
        except OSError:
            box = None
        return ((box[0] + box[2]) // 2, (box[1] + box[3]) // 2) if box else self.pointer()

    def pointer(self) -> tuple[int, int]:
        x, y = self.mac.pointer()
        return round(x), round(y)

    def still(self) -> bool:
        return self.reduced

    def held(self, code: int) -> bool:
        return self.mac.button_down(0) if code == 0x01 else self.mac.key_down(self.KEYS[code])

    def measure(self, text: str, size: float, bold: bool = False) -> tuple[float, float]:
        key = (text, size, bold)
        if key not in self.sizes:
            told = self.ask(op="measure", text=text, size=size, bold=bold)
            if not told:
                return len(text) * size * 0.6, size * 1.25     # (near enough, and wide rather than narrow)
            if len(self.sizes) > 300:
                self.sizes.clear()
            self.sizes[key] = told["w"], told["h"]
        return self.sizes[key]


class _Drawn:
    """What _Sprite is on Windows: one small see-through window, drawn by the helper from a list of shapes."""

    made = 0

    def __init__(self, mac: _Mac, wide: float, high: float, window: bool = True):
        _Drawn.made += 1
        self.mac, self.id, self.wide, self.high = mac, _Drawn.made, max(1, int(wide + 0.999)), max(1, int(high + 0.999))
        self.shown, self.excluded, self.shapes, self.told, self.at = False, False, [], None, None

    def wipe(self) -> None:
        self.shapes = []

    def box(self, x, y, wide, high, radius, fill: int = 0, line: int = 0, width: float = 1.0) -> None:
        self.shapes.append(["box", x, y, wide, high, radius, fill, line, width])

    def circle(self, cx, cy, radius, fill: int = 0, line: int = 0, width: float = 1.0) -> None:
        self.shapes.append(["circle", cx, cy, radius, fill, line, width])

    def text(self, words: str, x, y, size: float, colour: int, bold: bool = False) -> None:
        self.shapes.append(["text", words, x, y, size, colour, bold])

    def put(self, x: int, y: int, strength: float = 1.0) -> None:
        at = int(x), int(y), round(max(0.0, min(1.0, strength)), 3)
        fresh = self.told != self.shapes
        if self.shown and at == self.at and not fresh:
            return                                             # (nothing has changed: nothing is said)
        picture = {"w": self.wide, "h": self.high, "shapes": self.shapes} if fresh else {}
        self.mac.say(op="put", id=self.id, x=at[0], y=at[1], a=at[2], **picture)
        self.told, self.at, self.shown = list(self.shapes), at, True

    def hide(self) -> None:
        if self.shown:
            self.mac.say(op="hide", id=self.id)
            self.shown = False

    def close(self) -> None:
        self.mac.say(op="close", id=self.id)
        self.shown = False


# ---------------------------------------------------------------------------------------------------- Windows
_KEPT: list = []


class _Windows:
    """The few parts of Windows this needs, with their own copies of the libraries so no other module's calls change."""

    def __init__(self):
        from ctypes import wintypes
        c, w = ctypes, wintypes
        self.user32, self.gdi32 = c.WinDLL("user32", use_last_error=True), c.WinDLL("gdi32", use_last_error=True)
        self.kernel32, self.gdiplus = c.WinDLL("kernel32", use_last_error=True), c.WinDLL("gdiplus")
        u, g, p, H, F, I = self.user32, self.gdi32, self.gdiplus, c.c_void_p, c.c_float, c.c_int
        self.WNDPROC = c.WINFUNCTYPE(c.c_ssize_t, H, c.c_uint, c.c_size_t, c.c_ssize_t)

        class WNDCLASSEXW(c.Structure):
            _fields_ = [("cbSize", c.c_uint), ("style", c.c_uint), ("lpfnWndProc", self.WNDPROC), ("cbClsExtra", I), ("cbWndExtra", I),
                        ("hInstance", H), ("hIcon", H), ("hCursor", H), ("hbrBackground", H), ("lpszMenuName", c.c_wchar_p),
                        ("lpszClassName", c.c_wchar_p), ("hIconSm", H)]

        class BLEND(c.Structure):
            _fields_ = [("op", c.c_ubyte), ("flags", c.c_ubyte), ("alpha", c.c_ubyte), ("format", c.c_ubyte)]

        class HEADER(c.Structure):
            _fields_ = [("biSize", c.c_uint32), ("biWidth", c.c_int32), ("biHeight", c.c_int32), ("biPlanes", c.c_uint16), ("biBitCount", c.c_uint16),
                        ("biCompression", c.c_uint32), ("biSizeImage", c.c_uint32), ("biXPelsPerMeter", c.c_int32), ("biYPelsPerMeter", c.c_int32),
                        ("biClrUsed", c.c_uint32), ("biClrImportant", c.c_uint32)]

        class MONITORINFO(c.Structure):
            _fields_ = [("cbSize", c.c_uint32), ("rcMonitor", w.RECT), ("rcWork", w.RECT), ("dwFlags", c.c_uint32)]

        class STARTUP(c.Structure):
            _fields_ = [("version", c.c_uint32), ("callback", H), ("no_thread", I), ("no_codecs", I)]

        class RECTF(c.Structure):
            _fields_ = [("x", F), ("y", F), ("w", F), ("h", F)]

        self.WNDCLASSEXW, self.BLEND, self.HEADER, self.MONITORINFO, self.RECTF, self.POINT, self.SIZE, self.MSG = (
            WNDCLASSEXW, BLEND, HEADER, MONITORINFO, RECTF, w.POINT, w.SIZE, w.MSG)

        def sign(function, result, *arguments):
            function.restype, function.argtypes = result, list(arguments)

        sign(u.SetThreadDpiAwarenessContext, H, H)
        sign(u.RegisterClassExW, c.c_uint16, c.POINTER(WNDCLASSEXW))
        sign(u.CreateWindowExW, H, c.c_uint32, c.c_wchar_p, c.c_wchar_p, c.c_uint32, I, I, I, I, H, H, H, H)
        sign(u.DestroyWindow, I, H)
        sign(u.ShowWindow, I, H, I)
        sign(u.DefWindowProcW, c.c_ssize_t, H, c.c_uint, c.c_size_t, c.c_ssize_t)
        sign(u.PeekMessageW, I, c.POINTER(w.MSG), H, c.c_uint, c.c_uint, c.c_uint)
        sign(u.TranslateMessage, I, c.POINTER(w.MSG))
        sign(u.DispatchMessageW, c.c_ssize_t, c.POINTER(w.MSG))
        sign(u.UpdateLayeredWindow, I, H, H, c.POINTER(w.POINT), c.POINTER(w.SIZE), H, c.POINTER(w.POINT), c.c_uint32, c.POINTER(BLEND), c.c_uint32)
        sign(u.GetDC, H, H)
        sign(u.ReleaseDC, I, H, H)
        sign(u.SetWindowDisplayAffinity, I, H, c.c_uint32)
        sign(u.GetAsyncKeyState, c.c_short, I)
        sign(u.GetCursorPos, I, c.POINTER(w.POINT))
        sign(u.MonitorFromPoint, H, w.POINT, c.c_uint32)
        sign(u.GetMonitorInfoW, I, H, c.POINTER(MONITORINFO))
        sign(u.GetForegroundWindow, H)
        sign(u.SystemParametersInfoW, I, c.c_uint, c.c_uint, H, c.c_uint)
        sign(u.GetWindowRect, I, H, c.POINTER(w.RECT))
        sign(u.SetWindowPos, I, H, H, I, I, I, I, c.c_uint)
        sign(g.CreateCompatibleDC, H, H)
        sign(g.CreateDIBSection, H, H, c.POINTER(HEADER), c.c_uint, c.POINTER(H), H, c.c_uint32)
        sign(g.SelectObject, H, H, H)
        sign(g.DeleteObject, I, H)
        sign(g.DeleteDC, I, H)
        sign(self.kernel32.GetModuleHandleW, H, c.c_wchar_p)
        sign(p.GdiplusStartup, I, c.POINTER(c.c_size_t), c.POINTER(STARTUP), H)
        sign(p.GdipCreateBitmapFromScan0, I, I, I, I, I, H, c.POINTER(H))
        sign(p.GdipGetImageGraphicsContext, I, H, c.POINTER(H))
        sign(p.GdipSetSmoothingMode, I, H, I)
        sign(p.GdipSetTextRenderingHint, I, H, I)
        sign(p.GdipSetPixelOffsetMode, I, H, I)
        sign(p.GdipGraphicsClear, I, H, c.c_uint32)
        sign(p.GdipFlush, I, H, I)
        sign(p.GdipCreatePen1, I, c.c_uint32, F, I, c.POINTER(H))
        sign(p.GdipDeletePen, I, H)
        sign(p.GdipCreateSolidFill, I, c.c_uint32, c.POINTER(H))
        sign(p.GdipDeleteBrush, I, H)
        sign(p.GdipDrawEllipse, I, H, H, F, F, F, F)
        sign(p.GdipFillEllipse, I, H, H, F, F, F, F)
        sign(p.GdipCreatePath, I, I, c.POINTER(H))
        sign(p.GdipAddPathArc, I, H, F, F, F, F, F, F)
        sign(p.GdipClosePathFigure, I, H)
        sign(p.GdipDrawPath, I, H, H, H)
        sign(p.GdipFillPath, I, H, H, H)
        sign(p.GdipDeletePath, I, H)
        sign(p.GdipCreateFontFamilyFromName, I, c.c_wchar_p, H, c.POINTER(H))
        sign(p.GdipCreateFont, I, H, F, I, I, c.POINTER(H))
        sign(p.GdipCreateStringFormat, I, I, c.c_uint16, c.POINTER(H))
        sign(p.GdipSetStringFormatFlags, I, H, I)
        sign(p.GdipDrawString, I, H, c.c_wchar_p, I, H, c.POINTER(RECTF), H, H)
        sign(p.GdipMeasureString, I, H, c.c_wchar_p, I, H, c.POINTER(RECTF), H, c.POINTER(RECTF), c.POINTER(I), c.POINTER(I))
        sign(p.GdipDeleteGraphics, I, H)
        sign(p.GdipDisposeImage, I, H)
        try:
            self.shcore = c.WinDLL("shcore")
            sign(self.shcore.GetDpiForMonitor, I, H, I, c.POINTER(c.c_uint), c.POINTER(c.c_uint))
        except (OSError, AttributeError):
            self.shcore = None

        try:
            u.SetThreadDpiAwarenessContext(H(-4))             # this thread sees every screen in its true pixels
        except (OSError, AttributeError):
            pass
        token = c.c_size_t()
        if p.GdiplusStartup(c.byref(token), c.byref(STARTUP(1, None, 0, 0)), None):
            raise OSError("GDI+ did not start")
        self.instance = self.kernel32.GetModuleHandleW(None)

        def proc(handle, message, wparam, lparam):
            if message == 0x0084:                             # WM_NCHITTEST: nothing here can be hit
                return -1
            if message == 0x0021:                             # WM_MOUSEACTIVATE: nor does it ever take the keyboard
                return 3
            return u.DefWindowProcW(handle, message, wparam, lparam)

        self.proc = self.WNDPROC(proc)
        _KEPT.append(self.proc)                               # (for good: Windows may call it for as long as the class is known)
        self.name = f"JarvisOverlay{os.getpid()}n{len(_KEPT)}"
        u.RegisterClassExW(c.byref(WNDCLASSEXW(c.sizeof(WNDCLASSEXW), 0, self.proc, 0, 0, self.instance, None, None, None, None, self.name, None)))
        self.fonts, self.format = {}, c.c_void_p()
        p.GdipCreateStringFormat(0, 0, c.byref(self.format))
        p.GdipSetStringFormatFlags(self.format, 0x1000 | 0x0800)     # one line; spaces at the end count
        self.scratch = _Sprite(self, 4, 4, window=False)

    def sprite(self, wide, high, window: bool = True, seen: bool = False):
        return _Sprite(self, wide, high, window, seen)

    def settle(self) -> None:
        """(What is hidden is off the screen at once.)"""

    def pump(self) -> None:
        message = self.MSG()
        while self.user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            self.user32.TranslateMessage(ctypes.byref(message))
            self.user32.DispatchMessageW(ctypes.byref(message))

    def screen_at(self, x: int, y: int) -> tuple[tuple[int, int, int, int], float]:
        """The screen showing this point: the part of it that is free of the taskbar, and how much Windows enlarges things on it."""
        monitor = self.user32.MonitorFromPoint(self.POINT(int(x), int(y)), 2)
        info = self.MONITORINFO(ctypes.sizeof(self.MONITORINFO))
        self.user32.GetMonitorInfoW(monitor, ctypes.byref(info))
        scale = 1.0
        if self.shcore:
            dpi_x, dpi_y = ctypes.c_uint(96), ctypes.c_uint(96)
            if not self.shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)):
                scale = max(1.0, dpi_x.value / 96)
        work, whole = info.rcWork, info.rcMonitor
        # (a taskbar that hides itself takes no room until it slides up: room is left for it all the same)
        bottom = work.bottom - (round(40 * scale) if work.bottom >= whole.bottom else 0)
        return (work.left, work.top, work.right, bottom), scale

    def front_point(self) -> tuple[int, int]:
        """A point of the window in front (the pointer's own place if there is none)."""
        from ctypes import wintypes
        rect, handle = wintypes.RECT(), self.user32.GetForegroundWindow()
        if handle and self.user32.GetWindowRect(handle, ctypes.byref(rect)) and rect.right > rect.left:
            return (rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2
        return self.pointer()

    def pointer(self) -> tuple[int, int]:
        point = self.POINT()
        self.user32.GetCursorPos(ctypes.byref(point))
        return point.x, point.y

    def still(self) -> bool:
        """Has the owner switched off Windows' animations?"""
        moving = ctypes.c_int(1)
        self.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(moving), 0)      # SPI_GETCLIENTAREAANIMATION
        return not moving.value

    def held(self, code: int) -> bool:
        return bool(self.user32.GetAsyncKeyState(code) & 0x8000)

    def font(self, size: float, bold: bool):
        key = (round(size * 4), bold)
        if key not in self.fonts:
            family, font = ctypes.c_void_p(), ctypes.c_void_p()
            for name in ("Segoe UI Variable Text", "Segoe UI", "Arial"):
                if not self.gdiplus.GdipCreateFontFamilyFromName(name, None, ctypes.byref(family)) and family:
                    break
            self.gdiplus.GdipCreateFont(family, size, 1 if bold else 0, 2, ctypes.byref(font))
            self.fonts[key] = font
        return self.fonts[key]

    def measure(self, text: str, size: float, bold: bool = False) -> tuple[float, float]:
        box, room = self.RECTF(), self.RECTF(0, 0, 4000, 400)
        self.gdiplus.GdipMeasureString(self.scratch.g, text, len(text), self.font(size, bold), ctypes.byref(room), self.format, ctypes.byref(box), None, None)
        return box.w, box.h


class _Sprite:
    """One small see-through window and the picture in it."""

    def __init__(self, win: _Windows, wide: float, high: float, window: bool = True, seen: bool = False):
        c = ctypes
        self.win, self.wide, self.high = win, max(1, int(wide + 0.999)), max(1, int(high + 0.999))
        self.hwnd, self.shown, self.excluded = None, False, False
        if window:
            # layered, click-through, always on top, not in the taskbar or Alt+Tab, never activated
            self.hwnd = win.user32.CreateWindowExW(0x00080000 | 0x00000020 | 0x00000008 | 0x00000080 | 0x08000000, win.name, "", 0x80000000,
                                                   0, 0, self.wide, self.high, None, None, win.instance, None)
            if not self.hwnd:
                raise OSError("no window")
            self.excluded = bool(not seen and win.user32.SetWindowDisplayAffinity(self.hwnd, 0x11))   # not in pictures of the screen
        self.bits, self.desk = c.c_void_p(), win.user32.GetDC(None)
        self.dc = win.gdi32.CreateCompatibleDC(self.desk)
        header = win.HEADER(c.sizeof(win.HEADER), self.wide, -self.high, 1, 32, 0, 0, 0, 0, 0, 0)
        self.bitmap = win.gdi32.CreateDIBSection(self.dc, c.byref(header), 0, c.byref(self.bits), None, 0)
        if not self.bitmap or not self.bits:
            raise OSError("no picture")
        self.old = win.gdi32.SelectObject(self.dc, self.bitmap)
        self.image, self.g = c.c_void_p(), c.c_void_p()
        p = win.gdiplus
        if p.GdipCreateBitmapFromScan0(self.wide, self.high, self.wide * 4, 0x000E200B, self.bits, c.byref(self.image)) or \
                p.GdipGetImageGraphicsContext(self.image, c.byref(self.g)):
            raise OSError("no drawing")
        p.GdipSetSmoothingMode(self.g, 4)
        p.GdipSetTextRenderingHint(self.g, 4)
        p.GdipSetPixelOffsetMode(self.g, 2)

    # ---- drawing
    def wipe(self) -> None:
        self.win.gdiplus.GdipGraphicsClear(self.g, 0)

    def _path(self, x, y, wide, high, radius):
        p, path = self.win.gdiplus, ctypes.c_void_p()
        p.GdipCreatePath(0, ctypes.byref(path))
        d = max(0.1, min(radius * 2, wide, high))
        for ax, ay, start in ((x, y, 180), (x + wide - d, y, 270), (x + wide - d, y + high - d, 0), (x, y + high - d, 90)):
            p.GdipAddPathArc(path, ax, ay, d, d, start, 90)
        p.GdipClosePathFigure(path)
        return path

    def box(self, x, y, wide, high, radius, fill: int = 0, line: int = 0, width: float = 1.0) -> None:
        p, path = self.win.gdiplus, self._path(x, y, wide, high, radius)
        if fill:
            brush = ctypes.c_void_p()
            p.GdipCreateSolidFill(fill, ctypes.byref(brush))
            p.GdipFillPath(self.g, brush, path)
            p.GdipDeleteBrush(brush)
        if line:
            pen = ctypes.c_void_p()
            p.GdipCreatePen1(line, width, 2, ctypes.byref(pen))
            p.GdipDrawPath(self.g, pen, path)
            p.GdipDeletePen(pen)
        p.GdipDeletePath(path)

    def circle(self, cx, cy, radius, fill: int = 0, line: int = 0, width: float = 1.0) -> None:
        p = self.win.gdiplus
        if fill:
            brush = ctypes.c_void_p()
            p.GdipCreateSolidFill(fill, ctypes.byref(brush))
            p.GdipFillEllipse(self.g, brush, cx - radius, cy - radius, radius * 2, radius * 2)
            p.GdipDeleteBrush(brush)
        if line:
            pen = ctypes.c_void_p()
            p.GdipCreatePen1(line, width, 2, ctypes.byref(pen))
            p.GdipDrawEllipse(self.g, pen, cx - radius, cy - radius, radius * 2, radius * 2)
            p.GdipDeletePen(pen)

    def text(self, words: str, x, y, size: float, colour: int, bold: bool = False) -> None:
        p, brush = self.win.gdiplus, ctypes.c_void_p()
        p.GdipCreateSolidFill(colour, ctypes.byref(brush))
        room = self.win.RECTF(x, y, 4000, 400)
        p.GdipDrawString(self.g, words, len(words), self.win.font(size, bold), ctypes.byref(room), self.win.format, brush)
        p.GdipDeleteBrush(brush)

    # ---- on the screen
    def put(self, x: int, y: int, strength: float = 1.0) -> None:
        win, c = self.win, ctypes
        win.gdiplus.GdipFlush(self.g, 1)
        blend = win.BLEND(0, 0, max(0, min(255, int(strength * 255))), 1)
        win.user32.UpdateLayeredWindow(self.hwnd, self.desk, c.byref(win.POINT(int(x), int(y))), c.byref(win.SIZE(self.wide, self.high)), self.dc,
                                       c.byref(win.POINT(0, 0)), 0, c.byref(blend), 2)
        if not self.shown:
            win.user32.ShowWindow(self.hwnd, 4)               # shown without being made the active window
            win.user32.SetWindowPos(self.hwnd, c.c_void_p(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)
            self.shown = True

    def hide(self) -> None:
        if self.hwnd and self.shown:
            self.win.user32.ShowWindow(self.hwnd, 0)
            self.shown = False

    def close(self) -> None:
        win = self.win
        win.gdiplus.GdipDeleteGraphics(self.g)
        win.gdiplus.GdipDisposeImage(self.image)
        win.gdi32.SelectObject(self.dc, self.old)
        win.gdi32.DeleteObject(self.bitmap)
        win.gdi32.DeleteDC(self.dc)
        win.user32.ReleaseDC(None, self.desk)
        if self.hwnd:
            win.user32.DestroyWindow(self.hwnd)
        self.hwnd = None


class _Stage:
    """Everything that is on the screen this moment, and the loop that keeps it moving. Lives in the drawing thread."""

    def __init__(self, live: Live):
        self.live, self.win = live, _screen()
        self.line = None           # the line: {"sprite", "text", "kind", "x", "y", "low", "high", "scale", "born", "leaving", "moved", "to"}
        self.marks, self.taps = [], []
        self.esc, self.working, self.said, self.rest_at = EscTwice(), False, 0.0, 0.0
        self.asking, self.asked, self.left_down, self.hidden = False, 0.0, False, False
        self.berth, self.still, self.looked = Berth(), self.win.still(), time.monotonic()
        self.eye = None            # live mode's sign: {"sprite", "x", "y", "born", "put"}

    def _eye(self, on: bool) -> None:
        """The sign that JARVIS is reading the window in front: small, at the top of the screen, there for as long as live
        mode is on, so it is never on without its owner seeing that it is."""
        if self.eye:
            self.eye["sprite"].close()
            self.eye = None
        if not on:
            return
        win = self.win
        area, scale = win.screen_at(*win.front_point())
        size, pad, dot = 12.5 * scale, 13 * scale, 4 * scale
        name, words = "JARVIS Live", "reading the window in front"
        name_w, name_h = win.measure(name, size, True)
        words_w, words_h = win.measure(words, size)
        high = round(30 * scale)
        wide = pad + dot * 2 + 8 * scale + name_w + 8 * scale + words_w + pad
        sprite = win.sprite(wide + 2, high + 2, seen=self.live.seen)
        sprite.wipe()
        sprite.box(1, 1, wide, high, high / 2, PANEL, EDGE, max(1.0, scale))
        middle = 1 + high / 2
        sprite.circle(1 + pad + dot, middle, dot, CORAL)          # (the colour of "something is being shared", not of work)
        x = 1 + pad + dot * 2 + 8 * scale
        sprite.text(name, x, middle - name_h / 2, size, INK, True)
        sprite.text(words, x + name_w + 8 * scale, middle - words_h / 2, size, MUTED)
        x, y = eye_place(area, sprite.wide, sprite.high, scale, own_boxes())
        self.eye = {"sprite": sprite, "x": x, "y": y, "born": time.monotonic(), "put": 0.0}

    # ---- making the pictures
    def _line(self, text: str, kind: str = "work", at=None) -> None:
        win = self.win
        area, scale = win.screen_at(*(at or win.front_point()))
        hint = "Press Esc twice to stop" if kind == "work" else ""
        size, pad, gap, dot = 13.5 * scale, 15 * scale, 12 * scale, 4.5 * scale
        name_w, name_h = win.measure("JARVIS", 12 * scale, True)           # who is doing it
        name_w += 8 * scale
        text_w, text_h = win.measure(text, size, True)
        hint_w = win.measure(hint, size)[0] if hint else 0
        high = round(36 * scale)
        wide = pad + dot * 2 + 9 * scale + name_w + text_w + ((gap * 2 + scale + hint_w) if hint else 0) + pad
        sprite = win.sprite(wide + 2, high + 2, seen=self.live.seen)
        self.live.excluded = sprite.excluded or self.live.seen
        sprite.wipe()
        sprite.box(1, 1, wide, high, high / 2, PANEL, EDGE, max(1.0, scale))
        middle = 1 + high / 2
        sprite.circle(1 + pad + dot, middle, dot, CYAN if kind == "work" else CORAL)
        x = 1 + pad + dot * 2 + 9 * scale
        sprite.text("JARVIS", x, middle - name_h / 2, 12 * scale, CYAN if kind == "work" else CORAL, True)
        x += name_w
        sprite.text(text, x, middle - text_h / 2, size, INK, True)
        if hint:
            x += text_w + gap
            sprite.box(x, middle - 8 * scale, max(1.0, scale), 16 * scale, 0.5, 0x40FFFFFF)
            sprite.text(hint, x + scale + gap, middle - text_h / 2, size, MUTED)
        left = round((area[0] + area[2] - sprite.wide) / 2)
        low, high_up = round(area[3] - 26 * scale - sprite.high), round(area[1] + 26 * scale)
        now, before = time.monotonic(), self.line
        same = before and not before["leaving"] and (before["low"], before["high"]) == (low, high_up)      # (still on that screen)
        if not same:
            self.berth = Berth()
        self.line = {"sprite": sprite, "text": text, "kind": kind, "x": left, "y": low, "low": low, "high": high_up, "scale": scale,
                     "born": before["born"] if before and not before["leaving"] else now, "leaving": 0.0, "moved": 0.0, "to": low}
        if same:                                               # new words in the place it has, or on its way as it was
            self.line.update({key: before[key] for key in ("y", "moved", "to")})
        if before:
            before["sprite"].close()
        self._aside(now, told=True)
        if not same:
            self.line.update(y=self.line["to"], moved=0.0)     # (just come: it starts in the right place)

    def _aside(self, now: float, tap=None, told: bool = False) -> None:
        """The line steps out of the way of a click or a mark, to the top of the screen, and comes back when that is over."""
        line = self.line
        if not line or line["leaving"]:
            return
        size = line["sprite"].wide, line["sprite"].high
        up = self.berth.choose((line["x"], line["low"], *size), (line["x"], line["high"], *size), 24 * line["scale"],
                               [m["box"] for m in self.marks if not m["leaving"]], now, tap, told)
        to = line["high"] if up else line["low"]
        if to != line["to"]:
            line.update(to=to, moved=now)

    def _mark(self, box, note: str) -> None:
        win = self.win
        area, scale = win.screen_at(box[0] + box[2] // 2, box[1] + box[3] // 2)
        spot = box[2] <= 1 and box[3] <= 1                     # a place with no size of its own gets a circle
        left, top, wide, high = ring_box(box, 7 * scale, (42 if spot else 30) * scale)
        edge = 6 * scale                                       # room for the soft dark line under the bright one
        ring = win.sprite(wide + edge * 2, high + edge * 2, seen=self.live.seen)
        ring.wipe()
        radius = wide / 2 if spot else min(12 * scale, min(wide, high) / 2)
        ring.box(edge, edge, wide, high, radius, 0, SHADE, 5 * scale)       # a dark line under the bright one: seen on any colour
        ring.box(edge, edge, wide, high, radius, 0, VIOLET, 3 * scale)      # (not filled: a tinted button would look switched on)
        if spot:                                               # "here": a dot at the very place
            ring.circle(edge + wide / 2, edge + high / 2, 5 * scale, 0xCC14141C)
            ring.circle(edge + wide / 2, edge + high / 2, 3.5 * scale, VIOLET)
        chip = place = stem = stem_at = None
        if note:
            size, pad = 14 * scale, 12 * scale
            text_w, text_h = win.measure(note, size, True)
            chip = win.sprite(text_w + pad * 2 + 2, round(34 * scale) + 2, seen=self.live.seen)
            chip.wipe()
            chip.box(1, 1, chip.wide - 2, chip.high - 2, 10 * scale, PANEL, VIOLET, max(1.0, 1.5 * scale))
            chip.text(note, 1 + pad, chip.high / 2 - text_h / 2, size, INK, True)
            taken = [m["box"] for m in self.marks] + [(*m["spot"], m["chip"].wide, m["chip"].high) for m in self.marks if m["chip"]]
            outer = left - 1.5 * scale, top - 1.5 * scale, wide + 3 * scale, high + 3 * scale
            place = note_place(outer, (chip.wide, chip.high), area, 8 * scale, taken)
            tie = stem_place(outer, (*place, chip.wide, chip.high), 10 * scale)
            if tie:                                            # a short line from the ring to its note: the two are one thing
                x, y, along, down = tie
                stem = win.sprite(max(along, 4 * scale), max(down, 4 * scale), seen=self.live.seen)
                stem.wipe()
                stem.box(0, 0, stem.wide, stem.high, 0.5, SHADE)
                inner = scale if down else 0, 0 if down else scale
                stem.box(*inner, stem.wide - 2 * inner[0], stem.high - 2 * inner[1], 0.5, VIOLET)
                stem_at = round(x - (stem.wide / 2 if down else 0)), round(y - (0 if down else stem.high / 2))
        while len(self.marks) >= MOST_MARKS:
            self._drop(self.marks[0])
        self.marks.append({"ring": ring, "chip": chip, "stem": stem, "stem_at": stem_at, "at": (round(left - edge), round(top - edge)), "spot": place, "box": (left, top, wide, high),
                           "born": time.monotonic(), "leaving": 0.0})
        self._aside(time.monotonic())

    def _drop(self, mark) -> None:
        for part in ("ring", "chip", "stem"):
            if mark[part]:
                mark[part].close()
        self.marks.remove(mark)

    def _tap(self, x: int, y: int) -> None:
        _, scale = self.win.screen_at(x, y)
        side = round(64 * scale)
        self.taps.append({"sprite": self.win.sprite(side, side, seen=self.live.seen), "x": x, "y": y, "scale": scale, "born": time.monotonic()})
        self._aside(time.monotonic(), (x, y))

    # ---- one request from the tools
    def _take(self, job) -> bool:
        kind, now = job[0], time.monotonic()
        if kind == "status":
            self.working, self.said, self.rest_at = True, now, 0.0
            if job[1] and not (self.line and self.line["text"] == job[1] and self.line["kind"] == "work" and not self.line["leaving"]):
                self._line(job[1], "work", job[2])
            elif job[1]:
                self.line["leaving"] = 0.0
                self._aside(now, told=True)
        elif kind == "tap":
            self._tap(job[1], job[2])
        elif kind == "point":
            self._mark(job[1], job[2])
        elif kind == "clear":
            for mark in self.marks:
                mark["leaving"] = mark["leaving"] or now
        elif kind == "own":
            self.esc.own(now)
        elif kind == "eye":
            self._eye(job[1])
        elif kind == "hide":
            self.hidden = True
            for sprite in self._sprites():
                sprite.hide()
            self.win.settle()
            job[1].set()
        elif kind == "show":
            self.hidden = False
            if self.eye:
                self.eye["put"] = 0.0
        elif kind == "close":
            return False
        return True

    def _sprites(self):
        return ([self.line["sprite"]] if self.line else []) + ([self.eye["sprite"]] if self.eye else []) + [m[k] for m in self.marks for k in ("ring", "chip", "stem") if m[k]] + [t["sprite"] for t in self.taps]

    # ---- is the request still running?
    def _ask_alive(self) -> None:
        def ask():
            try:
                running = bool(self.live.alive())
            except Exception:  # noqa: BLE001 - if the app cannot say, the request counts as over
                running = False
            if not running and self.working and not self.rest_at:
                self.rest_at = time.monotonic()
            self.asking = False

        self.asking, self.asked = True, time.monotonic()
        threading.Thread(target=ask, daemon=True, name="jarvis-overlay-alive").start()

    def _stop(self) -> None:
        self.working = False
        self._line("Stopped", "stopped")
        self.line["leaving"] = self.live.hold = time.monotonic() + 1.4      # (a moment to be read before it fades)
        if self.live.on_stop:
            threading.Thread(target=self.live.on_stop, daemon=True, name="jarvis-overlay-stop").start()

    # ---- the loop
    def run(self) -> None:
        idle_since = None
        try:
            while True:
                while True:
                    try:
                        job = self.live.jobs.get_nowait()
                    except queue.Empty:
                        break
                    if not self._take(job):
                        return
                self.win.pump()
                now = time.monotonic()
                self._frame(now)
                eye = self.eye
                if eye and not self.hidden and now - eye["put"] > 1.0:      # (put again now and then: after being hidden for a picture)
                    if now - eye["born"] > 1.0:            # ...and on the screen its owner is working on, when there are two
                        area, scale = self.win.screen_at(*self.win.front_point())
                        eye["x"], eye["y"] = eye_place(area, eye["sprite"].wide, eye["sprite"].high, scale, own_boxes())
                    eye["sprite"].put(eye["x"], eye["y"], min(1.0, (now - eye["born"]) / 0.2 + 0.05))
                    eye["put"] = now if now - eye["born"] > 0.25 else 0.0
                if self.line or self.marks or self.taps or self.working:
                    idle_since = None
                    time.sleep(0.012 if (self.taps or self._moving(now)) else 0.03)
                elif self.eye:
                    idle_since = None                      # the sign stays for as long as live mode is on
                    time.sleep(0.05 if now - self.eye["born"] < 0.3 else 0.2)
                else:
                    idle_since = idle_since or now
                    if now - idle_since > 20:
                        with self.live.lock:                   # nothing to show: the thread ends (the next request starts another)
                            if self.live.jobs.empty():
                                self.live.thread = None
                                return
                    time.sleep(0.1)
        finally:
            for sprite in self._sprites() + [self.win.scratch]:
                try:
                    sprite.close()
                except Exception:  # noqa: BLE001
                    pass

    def _moving(self, now: float) -> bool:
        line = self.line
        return bool(line and (now - line["born"] < 0.2 or line["leaving"] or line["moved"])) or any(now - m["born"] < 1.6 or m["leaving"] for m in self.marks)

    def _frame(self, now: float) -> None:
        win = self.win
        if now - self.looked > 5:
            self.still, self.looked = win.still(), now
        # Is JARVIS still at work? The tools say when they act; the app says when the request is over.
        if self.working:
            if self.live.alive and not self.asking and not self.rest_at and now - self.said > 1.0 and now - self.asked > 1.0:
                self._ask_alive()
            if (self.rest_at and now - self.rest_at > REST_SECONDS) or now - self.said > (QUIET_SECONDS if self.live.alive else 6.0):
                self.working = False
            elif self.esc.feed(win.held(0x1B), now):
                self._stop()
        else:
            if self.esc.feed(win.held(0x1B), now):             # nothing to stop: Esc twice takes the marks away instead
                for mark in self.marks:
                    mark["leaving"] = mark["leaving"] or now
        if self.line and not self.working and not self.line["leaving"]:
            self.line["leaving"] = now
        # A mark has done its work once its owner clicks what it points at.
        down = win.held(0x01)
        if down and not self.left_down and self.marks:
            x, y = win.pointer()
            for mark in self.marks:
                left, top, wide, high = mark["box"]
                if left <= x <= left + wide and top <= y <= top + high and not mark["leaving"]:
                    mark["leaving"] = now + 0.15
        self.left_down = down
        if self.hidden:
            return
        line = self.line
        if line:
            leaving = line["leaving"]
            strength = min(1.0, (now - line["born"]) / 0.16) if not leaving else max(0.0, 1 - max(0.0, now - leaving) / 0.35)
            if leaving and strength <= 0:
                line["sprite"].close()
                self.line = None
            else:
                rise = 0 if self.still else (1 - min(1.0, (now - line["born"]) / 0.16)) * 6
                if line["moved"]:
                    there, part = crossing(now - line["moved"])
                    strength *= part
                    if there:
                        line["y"] = line["to"]
                        if part >= 1:
                            line["moved"] = 0.0
                line["sprite"].put(line["x"], line["y"] + round(rise), strength)
        for mark in list(self.marks):
            age = now - mark["born"]
            if not mark["leaving"] and age > MARK_SECONDS:
                mark["leaving"] = now
            leaving = mark["leaving"]
            strength = (1.0 if self.still else min(1.0, age / 0.18)) if not leaving else max(0.0, 1 - max(0.0, now - leaving) / 0.3)
            if leaving and strength <= 0:
                self._drop(mark)
                continue
            # (two slow breaths as it arrives, so the eye finds it; then it is still)
            breath = 1.0 if age > 1.6 or leaving or self.still else 0.72 + 0.28 * abs(((age / 0.8) % 1) * 2 - 1)
            mark["ring"].put(*mark["at"], strength * breath)
            if mark["stem"]:
                mark["stem"].put(*mark["stem_at"], strength)
            if mark["chip"]:
                mark["chip"].put(*mark["spot"], strength)
        for tap in list(self.taps):
            part = (now - tap["born"]) / TAP_SECONDS
            sprite, scale = tap["sprite"], tap["scale"]
            if self.still:
                opened, strength = 9 / 19, still_tap(now - tap["born"])        # (a ring of 16, which stays that size)
            else:
                opened, strength = ripple(part)
            if part >= 1 or strength <= 0:
                sprite.close()
                self.taps.remove(tap)
                continue
            centre, radius = sprite.wide / 2, (7 + 19 * opened) * scale
            sprite.wipe()
            sprite.circle(centre, centre, radius, 0, SHADE, 5 * scale)
            sprite.circle(centre, centre, radius, 0, VIOLET, 3 * scale)
            if part < 0.45 or self.still:
                sprite.circle(centre, centre, 4.2 * scale, 0xCC14141C)
                sprite.circle(centre, centre, 3.2 * scale, VIOLET)
            sprite.put(tap["x"] - sprite.wide // 2, tap["y"] - sprite.high // 2, strength)


def demo() -> None:    # pragma: no cover - for looking at it while developing: python -m jcc.overlay
    """Shows each thing once, at the pointer."""
    live = Live(alive=lambda: True)
    x, y = _pointer()
    live.status("Pressing “Save”", (x, y))
    live.point((x - 60, y - 16, 120, 32), "Turn this on")
    time.sleep(1.5)
    live.tap(x + 200, y)
    time.sleep(6)
    live.close()
    time.sleep(0.3)


if __name__ == "__main__":    # pragma: no cover
    demo()
