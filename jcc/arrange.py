"""Putting other apps' windows where their owner wants them: half of a screen, all of it, or behind the others.

Windows and macOS. Nothing here takes the keyboard away from what its owner is typing in: a window is placed without being
made the one in front, except that Windows itself brings a window forward when it is made full screen.
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess

from jcc import screens, system

PLACES = ("left", "right", "full", "behind", "any")
GOES = {"left": "on the left", "right": "on the right", "full": "full screen", "behind": "behind the others"}
NOT_HERE = "Placing windows is only available on Windows and macOS for now."
NEAR = 18                       # pixels a window may be off and still count as there (an invisible edge is 7, more on a scaled screen)
_PLACE = (("left", r"left|left(?: |-)?(?:half|side)"), ("right", r"right|right(?: |-)?(?:half|side)"),
          ("full", r"full|full ?screen|whole screen|maximi[sz]ed?|everything|biggest"), ("behind", r"behind|back|background|bottom|underneath|(?:behind|under) (?:the |all the )?(?:others?|rest|everything|other windows)"))


def place_in(words) -> str:
    """The place meant by some words ("the left half", "full screen", "behind everything"). "" when it is none of them."""
    said = re.sub(r"^(?:(?:on|in|to|onto|at|into|make it|send it) )*(?:(?:the|its|a) )?", "", " ".join(str(words or "").lower().split()))
    said = re.sub(r" of (?:the |my )?screen$", "", said)
    return next((name for name, pattern in _PLACE if re.fullmatch(pattern, said)), "")


def box_for(place: str, screen: dict) -> tuple[int, int, int, int]:
    """(left, top, width, height) of a place on a screen, inside its usable part (the taskbar stays in sight)."""
    left, top, right, bottom = screen["work"]
    width, half = right - left, (right - left) // 2
    if place == "left":
        return left, top, half, bottom - top
    if place == "right":
        return left + half, top, width - half, bottom - top
    return left, top, width, bottom - top


# ---------------------------------------------------------------------- moving
class _User32:
    """The calls to Windows that placing a window takes. Tests pass a stand-in with the same methods."""

    def __init__(self):
        self.api = ctypes.windll.user32

    def hung(self, handle: int) -> bool:
        return bool(self.api.IsHungAppWindow(ctypes.c_void_p(handle)))

    def sized(self, handle: int) -> bool:
        """Is it a window of an ordinary size (neither maximised nor minimised)?"""
        return not self.api.IsZoomed(ctypes.c_void_p(handle)) and not self.api.IsIconic(ctypes.c_void_p(handle))

    def full(self, handle: int) -> bool:
        return bool(self.api.IsZoomed(ctypes.c_void_p(handle)))

    def show(self, handle: int, how: int) -> None:
        self.api.ShowWindow(ctypes.c_void_p(handle), how)

    def outer(self, handle: int):
        """Where Windows says it is, with the invisible edge it is resized by."""
        from ctypes import wintypes
        box = wintypes.RECT()
        return (box.left, box.top, box.right, box.bottom) if self.api.GetWindowRect(ctypes.c_void_p(handle), ctypes.byref(box)) else None

    def drawn(self, handle: int):
        return screens.window_box(handle)

    def move(self, handle: int, left: int, top: int, width: int, height: int) -> bool:
        return bool(self.api.SetWindowPos(ctypes.c_void_p(handle), None, int(left), int(top), int(width), int(height), 0x0004 | 0x0010))

    def lower(self, handle: int) -> bool:
        return bool(self.api.SetWindowPos(ctypes.c_void_p(handle), ctypes.c_void_p(1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010))      # under every other window


def near(got, want, off: int = NEAR) -> bool:
    """Is a window (left, top, right, bottom) where it was sent (left, top, width, height), give or take a few pixels?"""
    return bool(got) and all(abs(a - b) <= off for a, b in zip(got, (want[0], want[1], want[0] + want[2], want[1] + want[3])))


def _settle(api, handle: int, want: tuple[int, int, int, int]) -> bool:
    """Give a window a box as it is drawn. A second time where needed: on a screen of another scaling the window changes
    its own size while it is moved there, and its invisible edge with it. The last time without counting that edge: an
    older app beside a screen of another scaling is sized for the wrong one as soon as its edge reaches over there."""
    for edge in (True, True, False):
        if not edge and near(api.drawn(handle), want):
            return True
        outer, drawn = api.outer(handle), api.drawn(handle)
        if not outer or not drawn:
            return False
        l, t, r, b = (o - d for o, d in zip(outer, drawn)) if edge else (0, 0, 0, 0)
        if not api.move(handle, want[0] + l, want[1] + t, want[2] + r - l, want[3] + b - t):
            return False
        if near(api.drawn(handle), want, 1):
            return True
    return near(api.drawn(handle), want)


def put(handle: int, place: str, screen: dict, api=None, mac=None) -> bool:
    """Put a window in a place on a screen. True only when it was seen to be there afterwards: some windows have a size of
    their own, and one that runs as administrator takes no orders from other programs."""
    if place not in PLACES or not handle or not screen:
        return False
    if api is None and system.kind() == "mac":
        from jcc import macdesk
        return macdesk.put(handle, place, screen, mac)
    if api is None and os.name != "nt":
        return False
    with screens.physical():
        api = api or _User32()
        if api.hung(handle):
            return False
        want, there = box_for(place, screen), on_screen(api.drawn(handle), screen)
        if place in ("behind", "any"):
            done = True
            if not there:
                _restore(api, handle)
                box = api.drawn(handle)
                if not box:
                    return False
                width, height = min(want[2], box[2] - box[0]), min(want[3], box[3] - box[1])
                done = _settle(api, handle, (want[0] + (want[2] - width) // 2, want[1] + (want[3] - height) // 2, width, height))
            return (api.lower(handle) and done) if place == "behind" else done
        if place == "full":
            if there and api.full(handle):
                return True
            if not there:
                _restore(api, handle)
                _settle(api, handle, want)               # onto that screen first: a window is maximised on the one it is on
            api.show(handle, 3)
            return api.full(handle)
        _restore(api, handle)
        return _settle(api, handle, want)


def on_screen(box, screen: dict) -> bool:
    """Is the middle of a window on this screen?"""
    if not box:
        return False
    x, y = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    return screen["left"] <= x < screen["left"] + screen["width"] and screen["top"] <= y < screen["top"] + screen["height"]


def _restore(api, handle: int) -> None:
    """Back to its own size (a maximised or minimised window cannot be moved), without making it the active one if that can be helped."""
    for how in (4, 9):
        if api.sized(handle):
            return
        api.show(handle, how)


# ---------------------------------------------------------------------- finding
def _plain(text) -> str:
    return re.sub(r"[\W_]+", "", str(text or "").lower())


def listed(win) -> list[dict]:
    """The open windows, front to back, each with the program it belongs to. `win` is jcc.voice_tools._Windows or a stand-in."""
    from jcc.policy import OWN_WINDOW
    from jcc.voice_tools import BROWSER
    try:
        rows = win.all()
    except Exception:  # noqa: BLE001 - windows that cannot be listed: none is known to be open
        return []
    app_of, found = getattr(win, "app", None), []
    for row in rows:
        title, program = str(row.get("title") or ""), ""
        if not title:
            continue
        try:
            program = str(app_of(row["handle"]) or "") if app_of else ""
        except Exception:  # noqa: BLE001
            program = ""
        found.append({"handle": row["handle"], "title": title, "program": program, "own": bool(OWN_WINDOW.search(title)), "browser": bool(BROWSER.search(title))})
    return found


def app_window(name: str, rows: list[dict], browsers: bool = False) -> dict | None:
    """An open window of the app called `name`: its program is called that ("Spotify"), or its title is or ends with the
    name ("Inbox - me@x.com - Outlook"). A browser tab of the same name is not the app, nor is JARVIS's own window.
    browsers: `name` may be a browser itself, whose windows end with its name."""
    low = " ".join(str(name).lower().split())
    if not low:
        return None
    for row in rows:
        if row["own"]:
            continue
        if row["browser"]:
            last = re.split(r"\s[-–—]\s", row["title"])[-1]
            if browsers and _plain(last) == _plain(low):
                return row
            continue
        words, program = " ".join(row["title"].lower().split()), row["program"].lower().replace(" ", "")
        if (program and program == low.replace(" ", "")) or words == low or re.search(r"(?:^|\s[-–—|]\s)" + re.escape(low) + r"$", words):
            return row
    return None


def place_named(name: str, place: str, win, found: list[dict] | None = None, put_=None) -> tuple[str, bool] | None:
    """Place an open window by the name of its app or a part of its title ("" for the one in front, JARVIS's own left out).
    Returns (its title, whether it went there), or None when there is no such window."""
    from jcc import winctl
    rows = [row for row in listed(win) if not row["own"]]
    row = app_window(name, rows, browsers=True) or winctl.find_window(name, rows) if name else next(iter(rows), None)
    if not row:
        return None
    found = screens.screens() if found is None else found
    here = screens.of_window(row["handle"], found) or (found[0] if found else None)
    done = (put_ or put)(row["handle"], place, here)
    if place != "behind":
        win.focus(row["handle"])                 # (half a screen under another window is no use to anybody)
    return row["title"], done


def folder_window(name: str, rows: list[dict]) -> dict | None:
    """The window showing a folder: File Explorer or the Finder call it by the folder's name."""
    want = re.compile(re.escape(name) + r"(?: and \d+ more tabs?)?(?: [-–] File Explorer)?", re.I)
    return next((row for row in rows if not row["own"] and not row["browser"] and row["program"].lower() in ("", "finder", "explorer") and want.fullmatch(row["title"].strip())), None)


def site_window(name: str, rows: list[dict]) -> dict | None:
    """A browser window with this website in front: its title has the site's name in it."""
    label = re.sub(r"^www\.", "", str(name).lower())
    label = label.rsplit(".", 1)[0].split(".")[-1] if "." in label else label
    return next((row for row in rows if row["browser"] and len(_plain(label)) >= 3 and re.search(r"(?<![a-z0-9])" + re.escape(label) + r"(?![a-z0-9])", row["title"].lower())), None)


def open_playlist(ident: str, run=None) -> None:
    """Show a playlist in the Spotify app. `ident` is checked to be Spotify's own 22 letters and digits by whoever calls."""
    link = "spotify:playlist:" + ident
    if system.kind() == "windows" and run is None:
        os.startfile(link)  # noqa: S606 - a fixed kind of link with a checked id
        return
    (run or subprocess.Popen)(["open", link], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
