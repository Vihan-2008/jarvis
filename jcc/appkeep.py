"""Holds windows of other programs over their panels in JARVIS's window, and gives them back as they were. Windows only.

    python -m jcc.appkeep <note file>

A program of its own, so that it outlives JARVIS: when JARVIS ends, however it ends, the windows go back where they were.
An app is never closed, restyled or made part of JARVIS: it keeps its window, and the only things changed are where that
window is, how large, and what it lies over. While its panel cannot show it (a question, a drag, another panel on top) it
lies right under JARVIS's window; with JARVIS minimised it is minimised too, so its button on the taskbar always works.

What a window was like is on disk before anything about it is changed (`Note`). Whatever is still in that file at the next
start is put back then, but only when it is the same window of the same program and still where it was left: Windows gives
the number of a closed window to another one.

It is told what to do on its input and says what happened on its output, one JSON object on each line:
    in   {"do": "hold", "id", "window", "host", "frame": [x, y, w, h], "show"}   the frame is in pixels, inside JARVIS's window
         {"do": "frame", "id", "frame", "show"}      {"do": "give", "id", "how": "front" | "behind"}
    out  {"e": "ready", "back": n}     {"e": "held", "id"}     {"e": "no", "id", "why": "admin" | "gone" | "stuck"}
         {"e": "big", "id", "least": [w, h]}   it does not get as small as the frame, and stays out of sight until it fits
         {"e": "gone", "id", "why": "closed" | "minimised" | "given" | "jarvis" | "moving"}
         {"e": "max", "id"}   its own Maximise was pressed      {"e": "asks", "id"}   it asks something while out of sight
         {"e": "front", "on"}  whether one of the apps held is the one in use
Its input ends when the service does: then everything is given back.
"""
from __future__ import annotations

import ctypes
import json
import os
import sys
import threading
import time
from pathlib import Path

QUIET = 0x0010 | 0x4000 | 0x0200        # never activated, never waited for (it may hang), its owner's place left alone
STAY = 0x0001 | 0x0002                  # neither moved nor resized
SETTLE = 1.6                            # seconds an app has to take the size it is given
LATE = 0.7          # how long an app that is held may take to become smaller
OFF = 2                                 # pixels that count as the same place


# ---------------------------------------------------------------------- decided from plain values (tests/test_appkeep.py)
def pile(order: list, host, family: list, show: bool) -> list[tuple]:
    """What has to move so that an app (the last of `family`; the rest are its own dialogs, topmost first) lies over JARVIS's
    window, or under it. `order` is every window from the top down. Each step is (window, "over" | "under"). Nothing when it
    is right already, so what this program does itself never sets it off again."""
    if host not in order:
        return []
    at = order.index(host)
    if show:                                # (each goes right over JARVIS, one after the other: the topmost first, the app last)
        return [(one, "over") for one in family if one in order] if any(one in order and order.index(one) > at for one in family) else []
    over = [one for one in family if one in order and order.index(one) < at]
    return [(one, "under") for one in over[::-1]]


def brings(order: list, host, family: list, others) -> bool:
    """The app came to the front. Must JARVIS's window come along? Only when windows of other programs lie between the two."""
    if host not in order or family[-1] not in order:
        return False
    between = order[order.index(family[-1]) + 1:order.index(host)]
    return any(one in others for one in between)


def near(one, other, off: int = OFF) -> bool:
    return bool(one) and bool(other) and all(abs(a - b) <= off for a, b in zip(one, other))


def same(row: dict, now: dict | None) -> bool:
    """Is this window (now) the one a note was written about?"""
    return bool(now) and all(row.get(key) and row.get(key) == now.get(key) for key in ("pid", "started", "program", "class"))


class Often:
    """Lets something happen so many times in so many seconds: two programs that both insist on a place must not go on for ever."""
    def __init__(self, times: int, seconds: float, clock=time.monotonic):
        self.times, self.seconds, self.clock, self.at = times, seconds, clock, []

    def yes(self) -> bool:
        now = self.clock()
        self.at = [one for one in self.at if now - one < self.seconds]
        if len(self.at) >= self.times:
            return False
        self.at.append(now)
        return True


class Note:
    """What every held window was like, on disk before it is touched."""
    def __init__(self, path: Path):
        self.path = Path(path)
        self.rows: dict[str, dict] = {}

    def read(self) -> list[dict]:
        try:
            rows = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            return []
        return [row for row in rows if isinstance(row, dict) and isinstance(row.get("window"), int)] if isinstance(rows, list) else []

    def write(self) -> None:
        if not self.rows:
            self.path.unlink(missing_ok=True)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_name(self.path.name + ".new")
        with open(new, "w", encoding="utf-8") as out:
            json.dump(list(self.rows.values()), out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(new, self.path)

    def keep(self, ident: str, row: dict) -> None:
        self.rows[ident] = row
        self.write()

    def drop(self, ident: str) -> None:
        if self.rows.pop(ident, None) is not None:
            self.write()


# ---------------------------------------------------------------------- Windows
def _windows():
    """The few calls this needs, with their types."""
    from ctypes import wintypes as w
    P, INT, BOOL, UINT = ctypes.c_void_p, ctypes.c_int, w.BOOL, w.UINT
    user, kernel, dwm = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("dwmapi")
    for lib, name, back, args in (
            (user, "GetWindowLongW", ctypes.c_long, [P, INT]), (user, "GetWindow", P, [P, UINT]), (user, "GetTopWindow", P, [P]), (user, "GetAncestor", P, [P, UINT]),
            (user, "SetWindowPos", BOOL, [P, P, INT, INT, INT, INT, UINT]), (user, "ShowWindowAsync", BOOL, [P, INT]), (user, "IsWindow", BOOL, [P]),
            (user, "IsIconic", BOOL, [P]), (user, "IsZoomed", BOOL, [P]), (user, "IsWindowVisible", BOOL, [P]), (user, "IsWindowEnabled", BOOL, [P]), (user, "GetWindowRect", BOOL, [P, P]),
            (user, "ClientToScreen", BOOL, [P, P]), (user, "GetWindowPlacement", BOOL, [P, P]), (user, "SetWindowPlacement", BOOL, [P, P]),
            (user, "GetWindowThreadProcessId", w.DWORD, [P, P]), (user, "GetClassNameW", INT, [P, w.LPWSTR, INT]), (user, "GetForegroundWindow", P, []),
            (user, "PostThreadMessageW", BOOL, [w.DWORD, UINT, P, P]), (user, "UnhookWinEvent", BOOL, [P]), (user, "SetProcessDpiAwarenessContext", BOOL, [P]),
            (user, "MsgWaitForMultipleObjects", w.DWORD, [w.DWORD, P, BOOL, w.DWORD, w.DWORD]),
            (user, "PeekMessageW", BOOL, [P, P, UINT, UINT, UINT]), (user, "TranslateMessage", BOOL, [P]), (user, "DispatchMessageW", ctypes.c_ssize_t, [P]),
            (kernel, "OpenProcess", P, [w.DWORD, BOOL, w.DWORD]), (kernel, "CloseHandle", BOOL, [P]), (kernel, "GetProcessTimes", BOOL, [P, P, P, P, P]),
            (kernel, "QueryFullProcessImageNameW", BOOL, [P, w.DWORD, w.LPWSTR, P]), (kernel, "GetCurrentThreadId", w.DWORD, []),
            (kernel, "CreateMutexW", P, [P, BOOL, w.LPCWSTR]), (kernel, "WaitForSingleObject", w.DWORD, [P, w.DWORD]),
            (dwm, "DwmGetWindowAttribute", ctypes.c_long, [P, w.DWORD, P, w.DWORD])):
        call = getattr(lib, name)
        call.restype, call.argtypes = back, args

    class Placement(ctypes.Structure):
        _fields_ = [("length", UINT), ("flags", UINT), ("show", UINT), ("least", w.POINT), ("most", w.POINT), ("normal", w.RECT)]
    return user, kernel, dwm, w, Placement


class Screen:
    """The windows of this desktop. The only part that touches them."""
    def __init__(self):
        self.user, self.kernel, self.dwm, self.w, self.Placement = _windows()

    def exists(self, h) -> bool:
        return bool(h) and bool(self.user.IsWindow(h))

    def order(self) -> list[int]:
        """Every visible window from the top down."""
        found, h = [], self.user.GetTopWindow(None)
        while h and len(found) < 3000:
            if self.user.IsWindowVisible(h):
                found.append(h)
            h = self.user.GetWindow(h, 2)
        return found

    def family(self, app, order: list[int]) -> list[int]:
        """The app's own dialogs, topmost first, and the app."""
        return [h for h in order if h != app and self.user.GetAncestor(h, 3) == app] + [app]

    def pid(self, h) -> int:
        got = self.w.DWORD()
        self.user.GetWindowThreadProcessId(h, ctypes.byref(got))
        return got.value

    def rect(self, h) -> list[int]:
        r = self.w.RECT()
        self.user.GetWindowRect(h, ctypes.byref(r))
        return [r.left, r.top, r.right, r.bottom]

    def edge(self, h) -> list[int]:
        """How much of the window is the empty border Windows leaves around it for the mouse (left, top, right, bottom)."""
        r, full = self.w.RECT(), self.rect(h)
        if self.dwm.DwmGetWindowAttribute(h, 9, ctypes.byref(r), ctypes.sizeof(r)):
            return [0, 0, 0, 0]
        found = [r.left - full[0], r.top - full[1], full[2] - r.right, full[3] - r.bottom]
        return found if all(0 <= one <= 60 for one in found) else [0, 0, 0, 0]

    def placement(self, h) -> dict:
        p = self.Placement()
        p.length = ctypes.sizeof(p)
        self.user.GetWindowPlacement(h, ctypes.byref(p))
        return {"show": p.show, "flags": p.flags, "normal": [p.normal.left, p.normal.top, p.normal.right, p.normal.bottom]}

    def who(self, h) -> dict | None:
        """Which window this is, by more than its number."""
        if not self.exists(h):
            return None
        pid, name = self.pid(h), ctypes.create_unicode_buffer(260)
        self.user.GetClassNameW(h, name, 260)
        found = {"pid": pid, "started": 0, "program": "", "class": name.value}
        process = self.kernel.OpenProcess(0x1000, False, pid)          # may only ask what it is
        if process:
            times, path, size = [self.w.FILETIME() for _ in range(4)], ctypes.create_unicode_buffer(1040), self.w.DWORD(1040)
            if self.kernel.GetProcessTimes(process, *(ctypes.byref(one) for one in times)):
                found["started"] = times[0].dwHighDateTime << 32 | times[0].dwLowDateTime
            if self.kernel.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(size)):
                found["program"] = path.value
            self.kernel.CloseHandle(process)
        return found

    def look(self, h) -> dict:
        return {"window": int(h), **(self.who(h) or {}), "placement": self.placement(h), "top": self.pinned(h)}

    def may(self, h) -> bool:
        """Windows lets no program move the window of one that runs as administrator. Asked with a change that changes nothing."""
        ctypes.set_last_error(0)
        return bool(self.user.SetWindowPos(h, None, 0, 0, 0, 0, QUIET | STAY | 0x0004)) or ctypes.get_last_error() != 5

    def move(self, h, over, box=None) -> None:
        """Put it right under the window `over` (0: on top), and into `box` (left, top, width, height) when one is given."""
        x, y, a, b = box or (0, 0, 0, 0)
        self.user.SetWindowPos(h, over, x, y, a, b, QUIET | (0 if box else STAY))

    def above(self, h):
        """The window right over this one that can be seen; 0 when it is on top. (Never one that is always on top: Windows makes
        a window that is put right under such a one always on top as well.)"""
        h = self.user.GetWindow(h, 3)
        while h and not self.user.IsWindowVisible(h):
            h = self.user.GetWindow(h, 3)
        return h if h and not self.pinned(h) else 0

    def pinned(self, h) -> bool:
        return bool(self.user.GetWindowLongW(h, -20) & 8)

    def wait(self, done, most: float = 1.0) -> bool:
        until = time.monotonic() + most
        while not done():
            if time.monotonic() > until:
                return False
            time.sleep(0.01)
        return True


def give_back(screen: Screen, was: dict, how: str = "", host=0) -> bool:
    """A window as it was: its place, its size, and whether it was maximised or minimised. how: "front" leaves it on top and
    open, "behind" puts it under JARVIS's window."""
    h, user, want = was["window"], screen.user, dict(was["placement"])
    if not same(was, screen.who(h)):
        return False
    if not user.IsWindowVisible(h):              # (it put itself away, beside the clock for example: it comes back as it was, when it does)
        want["show"] = 0
    elif how == "front" and want["show"] == 2:
        want["show"] = 1
    elif user.IsIconic(h) and want["show"] != 2:       # (a place given to a minimised window is not kept: it comes up first)
        user.ShowWindowAsync(h, 4)
        screen.wait(lambda: not user.IsIconic(h))
    p = screen.Placement()
    p.length, p.flags = ctypes.sizeof(p), 4 | want["flags"]
    p.show = {1: 4, 2: 7}.get(want["show"], want["show"])                     # (as it was, without taking the keyboard)
    p.least = p.most = screen.w.POINT(-1, -1)
    p.normal = screen.w.RECT(*want["normal"])
    done = False
    for _ in range(3):
        user.SetWindowPlacement(h, ctypes.byref(p))
        done = screen.wait(lambda: want["show"] == 0 and screen.placement(h)["normal"] == want["normal"] or
                           {key: screen.placement(h)[key] for key in ("show", "normal")} == {key: want[key] for key in ("show", "normal")}, 0.5)
        if done:
            break
    if bool(was.get("top")) != screen.pinned(h):
        screen.move(h, ctypes.c_void_p(-1 if was.get("top") else -2).value)
    if how == "behind" and host and screen.exists(host) and user.IsWindowVisible(h):
        screen.move(h, host)
    return done


class Held:
    """One app over its panel."""
    def __init__(self, ident: str, window: int, frame: list, show: bool, was: dict):
        self.id, self.window, self.frame, self.show, self.was = ident, window, frame, show, was
        self.pid = was["pid"]
        self.low = False                # minimised along with JARVIS
        self.fits = None                # None: not known yet, and out of sight until it is; False: it does not get this small
        self.told = False               # that it is held
        self.asked = False              # that it asks something
        self.until = 0.0                # when it is looked at again, to see whether it took its place
        self.since = 0.0
        self.sized: tuple = ((), 0.0)                 # the size it was last asked to take, and when
        self.box = None                 # where it was last put
        self.moving = False             # by its owner's mouse
        self.last = time.monotonic()    # when it was last the window in use: that one lies on top of the others
        self.pulls = Often(6, 5.0)      # how often it is put back when it moves by itself
        self.hooks: list = []

    @property
    def seen(self) -> bool:
        return self.show and self.fits is True


class Keeper:
    def __init__(self, note: Path, say, screen: Screen | None = None):
        self.screen = screen or Screen()
        self.note, self.say = Note(note), say
        self.apps: dict[str, Held] = {}
        self.host = 0
        self.process = None
        self.hooks: list = []
        self.calm = Often(40, 1.0)
        self.front = False
        self.last = 0                                  # the window that was last in use, JARVIS's own included
        self.kind = ctypes.WINFUNCTYPE(None, ctypes.c_void_p, self.screen.w.DWORD, ctypes.c_void_p, self.screen.w.LONG, self.screen.w.LONG, self.screen.w.DWORD, self.screen.w.DWORD)
        self.told = self.kind(self.event)              # (kept: Windows calls it for as long as there are hooks)
        self.screen.user.SetWinEventHook.argtypes = [self.screen.w.DWORD, self.screen.w.DWORD, ctypes.c_void_p, self.kind, self.screen.w.DWORD, self.screen.w.DWORD, self.screen.w.DWORD]
        self.screen.user.SetWinEventHook.restype = ctypes.c_void_p

    # ------------------------------------------------------------------ what an earlier run left
    def leftovers(self) -> int:
        """Windows of a JARVIS that was ended together with its keeper. One that is not the same window any more, or that its
        owner has moved or resized since, is left alone."""
        rows, done = self.note.read(), 0
        for row in rows:
            try:
                left = row.get("left")
                if same(row, self.screen.who(row["window"])) and (not left or near(left, self.screen.placement(row["window"])["normal"])):
                    done += give_back(self.screen, row)
            except (KeyError, TypeError, ValueError, ctypes.ArgumentError):
                continue
        self.note.write()                               # (nothing is held yet: the file goes)
        return done

    # ------------------------------------------------------------------ told
    def tell(self, order: dict) -> None:
        do, ident = order.get("do"), str(order.get("id") or "")
        held = self.apps.get(ident)
        if do == "hold" and not held:
            self.hold(ident, int(order["window"]), int(order["host"]), [int(one) for one in order["frame"]], order.get("show") is True)
        elif do == "frame" and held:
            frame = [int(one) for one in order["frame"]]
            if frame[2:] != held.frame[2:]:
                held.fits = None
            held.frame, held.show = frame, order.get("show") is True
            self.put(held)
        elif do == "give" and held:
            self.give(held, "given", str(order.get("how") or ""))

    def hold(self, ident: str, window: int, host: int, frame: list, show: bool) -> None:
        screen = self.screen
        if not screen.exists(window) or not screen.exists(host) or any(one.window == window for one in self.apps.values()):
            return self.say({"e": "no", "id": ident, "why": "gone"})
        if not screen.may(window):
            return self.say({"e": "no", "id": ident, "why": "admin"})
        was = screen.look(window)
        if not (was.get("started") and was.get("program")):           # (it could not be known again after a crash)
            return self.say({"e": "no", "id": ident, "why": "admin"})
        self.note.keep(ident, was)                                      # from here on it can be put back, whoever dies
        held = self.apps[ident] = Held(ident, window, frame, show, was)
        self.home(host)
        if len(self.apps) == 1:
            self.last = 0
        self.used()
        if screen.user.IsZoomed(window):
            screen.user.ShowWindowAsync(window, 4)
            screen.wait(lambda: not screen.user.IsZoomed(window))
        elif screen.user.IsIconic(window):
            screen.user.ShowWindowAsync(window, 4)
            screen.wait(lambda: not screen.user.IsIconic(window))
            if screen.user.IsZoomed(window):
                screen.user.ShowWindowAsync(window, 1)
                screen.wait(lambda: not screen.user.IsZoomed(window))
        held.hooks = [self.hook(a, b, held.pid) for a, b in ((0x000A, 0x000B), (0x0016, 0x0017), (0x8001, 0x8003), (0x800B, 0x800B))]
        held.since = time.monotonic()
        self.put(held)

    def give(self, held: Held, why: str, how: str = "") -> None:
        for hook in held.hooks:
            self.screen.user.UnhookWinEvent(hook)
        self.apps.pop(held.id, None)
        try:
            back = give_back(self.screen, held.was, how, self.host)
        finally:
            self.note.drop(held.id)
        if not self.apps:
            self.home(0)
        self.say({"e": "gone", "id": held.id, "why": why, "back": back})
        self.used()

    def home(self, host: int) -> None:
        """JARVIS's window: watched while something is held over it, and no longer."""
        if host == self.host:
            return
        for hook in self.hooks:
            self.screen.user.UnhookWinEvent(hook)
        if self.process:
            self.screen.kernel.CloseHandle(self.process)
        self.host, self.hooks, self.process = host, [], None
        if host:
            pid = self.screen.pid(host)
            self.process = self.screen.kernel.OpenProcess(0x00100000, False, pid)
            self.hooks = [self.hook(a, b, pid) for a, b in ((0x800B, 0x800B), (0x0016, 0x0017), (0x8001, 0x8001))] + [self.hook(one, one, 0) for one in (0x8004, 0x0003)]

    def hook(self, first: int, last: int, pid: int):
        return self.screen.user.SetWinEventHook(first, last, None, self.told, pid, 0, 0)

    # ------------------------------------------------------------------ in its place
    def spot(self, held: Held) -> tuple[list[int], bool]:
        """Where its window goes on the screen, with the empty border outside the frame, and whether it is to be sized."""
        screen, (x, y, a, b) = self.screen, held.frame
        corner = screen.w.POINT(0, 0)
        screen.user.ClientToScreen(self.host, ctypes.byref(corner))
        x, y, edge, r = x + corner.x, y + corner.y, screen.edge(held.window), screen.rect(held.window)
        if screen.user.GetWindowLongW(held.window, -16) & 0x00040000:
            return [x - edge[0], y - edge[1], a + edge[0] + edge[2], b + edge[1] + edge[3]], True
        wide, high = r[2] - r[0], r[3] - r[1]                          # (a window that has one size only keeps it, in the middle)
        return [x + (a - wide) // 2, y + max(0, b - high) // 2, wide, high], False

    def put(self, held: Held) -> None:
        screen, user = self.screen, self.screen.user
        if held.moving or not screen.exists(self.host):
            return
        if user.IsIconic(self.host):
            if not held.low:
                held.low = True
                user.ShowWindowAsync(held.window, 7)
            return
        if held.low:
            held.low = False
            user.ShowWindowAsync(held.window, 4)
            screen.wait(lambda: not user.IsIconic(held.window), 0.3)
        box, _ = self.spot(held)
        order = screen.order()
        steps = pile(order, self.host, screen.family(held.window, order), held.seen)
        if [box[0], box[1], box[0] + box[2], box[1] + box[3]] != screen.rect(held.window):
            user.SetWindowPos(held.window, None, *box, QUIET | 0x0004)
        held.box = box
        held.until = time.monotonic() + 0.06
        self.stack(steps)

    def stack(self, steps: list) -> None:
        if not steps or not self.calm.yes():
            return
        screen = self.screen
        for window, where in steps:
            if where == "under":
                screen.move(window, self.host)
                continue
            over = screen.above(self.host)
            screen.move(window, over)
            if not over and not screen.wait(lambda: self.over(window), 0.05):
                # (JARVIS is the window in use: Windows may refuse "on top" to one that is not. Over everything and back is not refused.)
                screen.move(window, ctypes.c_void_p(-1).value)
                screen.move(window, ctypes.c_void_p(-2).value)
            held = next((one for one in self.apps.values() if one.window == window and one.box), None)
            if held:
                # Chrome, Edge and apps made with them stop drawing while another window covers them, and look again only when a
                # window moves, not when the pile changes: one pixel down and back, or they would come up grey.
                x, y, _, _ = held.box
                for at in (y + 1, y):
                    screen.user.SetWindowPos(window, None, x, at, 0, 0, QUIET | 0x0001 | 0x0004)

    def over(self, window) -> bool:
        order = self.screen.order()
        return window in order and self.host in order and order.index(window) < order.index(self.host)

    def look_again(self, held: Held) -> None:
        """Did it take its place? An app may refuse to be this small, answer late, or go somewhere else by itself."""
        screen, now = self.screen, time.monotonic()
        held.until = 0.0
        if held.low or held.moving or not held.box:
            return
        box, r = held.box, screen.rect(held.window)
        if held.sized[0] != box[2:]:
            held.sized = box[2:], now
        want = [box[0], box[1], box[0] + box[2], box[1] + box[3]]
        edge, (_, _, a, b) = screen.edge(held.window), held.frame
        seen = [r[2] - r[0] - edge[0] - edge[2], r[3] - r[1] - edge[1] - edge[3]]
        if near(r, want):
            if seen[0] > a + OFF or seen[1] > b + OFF:                 # (one size only, and larger than the frame)
                return self.too_large(held, seen)
            changed = held.fits is not True
            held.fits = True
            if changed:
                self.put(held)
            if not held.told:
                held.told = True
                self.say({"e": "held", "id": held.id})
            left = screen.placement(held.window)["normal"]
            if held.was.get("left") != left:
                held.was["left"] = left
                self.note.keep(held.id, held.was)
            return
        if near(r[:2], want[:2]) and (seen[0] > a + OFF or seen[1] > b + OFF) and now - held.since > 0.3:
            if held.told and now - held.sized[1] < LATE:               # (busy, and still as large as it was: not yet "cannot be smaller")
                screen.user.SetWindowPos(held.window, None, *box, QUIET | 0x0004)
                held.until = now + 0.12
                return
            return self.too_large(held, seen)
        if now - held.since > SETTLE and not held.told:
            return self.refuse(held, "stuck")
        if held.told and not held.pulls.yes():
            return self.give(held, "moving")
        user = screen.user
        user.SetWindowPos(held.window, None, *box, QUIET | 0x0004)
        held.until = now + 0.12

    def refuse(self, held: Held, why: str) -> None:
        self.give(held, why)

    def too_large(self, held: Held, seen: list) -> None:
        if held.fits is not False:
            held.fits = False
            self.say({"e": "big", "id": held.id, "least": seen})
            order = self.screen.order()
            self.stack(pile(order, self.host, self.screen.family(held.window, order), False))

    # ------------------------------------------------------------------ what Windows tells
    def event(self, _hook, event, h, what, child, _thread, _at) -> None:
        try:
            self.happened(event, h, what, child)
        except OSError:
            pass

    def happened(self, event: int, h, what: int, child: int) -> None:
        if event in (0x8004, 0x0003):
            return self.piled(event, h)
        if what or child:
            return
        if h == self.host:
            if event == 0x8001:                          # JARVIS's window was closed; its program may go on
                for held in list(self.apps.values()):
                    self.give(held, "jarvis")
                return
            for held in self.latest():
                self.put(held)
            return
        held = next((one for one in self.apps.values() if one.window == h), None)
        if not held:
            if event == 0x8002:
                self.dialog(h)
            return
        user = self.screen.user
        if event == 0x8001 or event == 0x8003 and not user.IsWindowVisible(h):
            return self.give(held, "closed")
        if event == 0x000A:
            held.moving = True
        elif event == 0x000B:
            held.moving = False
            self.put(held)
        elif event == 0x0016 and not held.low and not user.IsIconic(self.host):
            self.give_low(held)
        elif event == 0x800B and not held.moving and not held.low and held.box:
            if user.IsZoomed(h):
                user.ShowWindowAsync(h, 4)
                self.say({"e": "max", "id": held.id})
                held.until = time.monotonic() + 0.12
            elif not held.until and not user.IsIconic(h):
                held.until = time.monotonic() + 0.12

    def give_low(self, held: Held) -> None:
        """Its own Minimise was pressed: it is given back, and stays minimised."""
        self.screen.wait(lambda: self.screen.user.IsIconic(held.window), 0.5)
        shown = held.was["placement"]["show"]
        self.give(held, "minimised", "behind")
        if shown != 2 and self.screen.exists(held.window):
            self.screen.user.ShowWindowAsync(held.window, 7)

    def dialog(self, h) -> None:
        """A dialog of a held app opened. Over its app it can be seen; out of sight, the panel has to be brought up for it."""
        app = self.screen.user.GetAncestor(h, 3)
        held = next((one for one in self.apps.values() if one.window == app), None)
        if held and self.screen.user.IsWindowVisible(h) and not self.screen.user.IsWindowEnabled(app):
            self.put(held)
            if not held.seen:
                self.say({"e": "asks", "id": held.id})

    def piled(self, event: int, h) -> None:
        """The pile of windows changed, or another window came to the front. JARVIS up: the apps lie over it again. An app up:
        JARVIS comes along right under it, and never takes the keyboard, so neither sets the other off."""
        if not self.apps:
            return
        screen = self.screen
        order = screen.order()
        if event == 0x0003:
            root = screen.user.GetAncestor(h, 3) if h else 0
            held = next((one for one in self.apps.values() if one.window == root), None)
            if held:
                held.last = time.monotonic()
            if held and not held.low and not screen.user.IsIconic(self.host):
                self.bring(held, order)
                order = screen.order()
            self.used(root)
        for held in self.latest():
            if not held.low and not held.moving:
                self.stack(pile(order, self.host, screen.family(held.window, order), held.seen))

    def latest(self) -> list:
        """The apps, the one used last first: each goes under the one before it, so that one stays on top, and it is also the
        one that live mode reads while its owner types in JARVIS (jcc/liveview.py)."""
        return sorted(self.apps.values(), key=lambda one: -one.last)

    def bring(self, held: Held, order: list) -> None:
        screen, family = self.screen, self.screen.family(held.window, order)
        ours = {one.pid for one in self.apps.values()} | {screen.pid(self.host)}
        between = order[order.index(held.window) + 1:order.index(self.host)] if held.window in order and self.host in order and order.index(held.window) < order.index(self.host) else []
        others = {one for one in between if screen.pid(one) not in ours}
        if brings(order, self.host, family, others) and self.calm.yes():
            screen.move(self.host, held.window)

    def used(self, window: int = 0) -> None:
        """Which window has the keyboard. JARVIS remembers them: it works in the one its owner used last (jcc/apppanels.py)."""
        root = self.screen.user.GetAncestor(self.screen.user.GetForegroundWindow() or 0, 3) if self.apps else 0
        now = any(one.window == root for one in self.apps.values())
        if now != self.front:
            self.front = now
            self.say({"e": "front", "on": now})
        root = int(window or root or 0)
        if self.apps and root and root != self.last:
            self.last = root
            if self.screen.pid(root) != self.screen.pid(self.host):
                self.say({"e": "used", "window": root})

    # ------------------------------------------------------------------ for as long as JARVIS runs
    def run(self, orders: list, me: int) -> None:
        user, message = self.screen.user, self.screen.w.MSG()
        while True:
            waits = [one.until for one in self.apps.values() if one.until]
            most = 0xFFFFFFFF if not waits else max(1, int((min(waits) - time.monotonic()) * 1000))
            handles = (ctypes.c_void_p * 1)(self.process) if self.process else None
            if user.MsgWaitForMultipleObjects(1 if handles else 0, handles, False, most, 0x04FF) == 0 and handles:
                for held in list(self.apps.values()):              # JARVIS's window program ended
                    self.give(held, "jarvis")
                self.home(0)
            while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
                user.TranslateMessage(ctypes.byref(message))
                user.DispatchMessageW(ctypes.byref(message))
            while orders:
                order = orders.pop(0)
                if order is None:
                    for held in list(self.apps.values()):
                        self.give(held, "jarvis")
                    return
                try:
                    self.tell(order)
                except (KeyError, TypeError, ValueError, OSError) as problem:
                    self.say({"e": "error", "what": type(problem).__name__ + ": " + str(problem)[:200]})
            now = time.monotonic()
            for held in list(self.apps.values()):
                if held.until and held.until <= now and held.id in self.apps:
                    self.look_again(held)


def main() -> None:
    def say(what: dict) -> None:
        try:
            sys.stdout.write(json.dumps(what) + "\n")
            sys.stdout.flush()
        except (OSError, ValueError):                      # (JARVIS is gone: there is nobody to tell, and the work goes on)
            pass
    note = Path(sys.argv[1]).resolve()
    screen = Screen()
    screen.user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    # The keeper of a JARVIS that has just ended may still be giving windows back: it goes first.
    import hashlib
    lock = screen.kernel.CreateMutexW(None, False, "Local\\jarvis-apps-" + hashlib.sha256(str(note).lower().encode()).hexdigest()[:24])
    screen.kernel.WaitForSingleObject(lock, 8000)
    keeper = Keeper(note, say, screen)
    say({"e": "ready", "back": keeper.leftovers()})
    orders, me = [], screen.kernel.GetCurrentThreadId()

    def listen() -> None:
        for line in sys.stdin:
            try:
                found = json.loads(line)
            except ValueError:
                continue
            if isinstance(found, dict):
                orders.append(found)
                screen.user.PostThreadMessageW(me, 0x8000, None, None)
        orders.append(None)
        screen.user.PostThreadMessageW(me, 0x8000, None, None)
    message = screen.w.MSG()
    screen.user.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)       # (this thread can be sent messages from now on)
    threading.Thread(target=listen, daemon=True).start()
    keeper.run(orders, me)


if __name__ == "__main__":
    main()
