"""JARVIS's own app window, seen from the service: what it is asked to do, and what it says about its windows.

The app window, the small listening window and the Chat bar are one program (jcc/window, on Electron), the same on
Windows and on a Mac. It is a client of this service like the page it shows: it asks for its next orders with a request
that waits (POST /api/shell, with the tray key), and says in the same way which of its windows are open, shown and in
use. Before it does, the service proves to it that it really is JARVIS (`proof`).

`Panel` and `Bar` offer what jcc/mini.py's Mini and ChatBar offer (show, hide, ensure, drag, resize, close, alive,
shown, starting), so the assistant does not know which of the two it is talking to. Where the program is missing (from
source, on Linux) those Edge windows are used as before.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from jcc import system
from jcc.config import ROOT

FRESH = 20.0        # an order older than this is not carried out any more (the program was not running to take it)
QUIET = 45.0        # not heard from for this long: it is not running
BUNDLE_ID = "local.jarvis.desktop"


def program(root: Path = ROOT) -> Path | None:
    """JARVIS's own app program, when this copy has it."""
    if os.environ.get("JCC_NO_SHELL"):
        return None
    here = system.kind()
    if here == "windows":
        found = root / "runtime" / "desktop" / "JARVIS.exe"
        return found if found.is_file() else None
    if here == "mac":
        try:
            bundle = Path((root / ".app-bundle").read_text("utf-8").strip())
        except OSError:
            return None
        found = bundle / "Contents" / "MacOS" / "JARVIS"
        return found if (bundle / "Contents" / "Frameworks" / "Electron Framework.framework").exists() and found.is_file() else None
    return None


def command(found: Path, cfg, port: int, *more: str) -> list[str]:
    """How the program is started. On a Mac through macOS itself (`open`): what macOS allows JARVIS belongs to
    JARVIS.app, and would be asked for in another program's name if that program started it directly."""
    told = [f"--jarvis-state={cfg.state_dir}", f"--jarvis-port={port}", *more]
    if system.kind() == "mac":
        behind = ["-g", "-j"] if "--background" in more else []
        return ["/usr/bin/open", *behind, "-a", str(found.parents[2]), "--args", *told]
    return [str(found), *told]


def launch(cfg, port: int, *more: str, found: Path | None = None):
    """Start it (one that already runs is only told). The process, or None when this copy has no such program."""
    found = found or program()
    if not found:
        return None
    env = {name: value for name, value in system.browser_env().items() if not name.upper().startswith("ELECTRON_")}
    try:
        return subprocess.Popen(command(found, cfg, port, *more), cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=system.no_window(), **system.own_group())
    except OSError:
        return None


def proof(key: str, word) -> str:
    """The answer to the program's "are you really JARVIS?": its word, signed with the tray key."""
    if not isinstance(word, str) or not re.fullmatch(r"[0-9a-f]{32,128}", word):
        raise ValueError("Invalid request.")
    return hmac.new(key.encode(), b"jarvis-shell:" + word.encode(), hashlib.sha256).hexdigest()


class Shell:
    """The orders for the program, and the last it said about itself."""

    def __init__(self, cfg, port: int, start=None, clock=time.time):
        self.cfg, self.port, self.clock = cfg, port, clock
        self.start_program = start or (lambda: launch(cfg, port, "--background"))
        self.changed = threading.Condition()
        self.orders: list[tuple[int, float, dict]] = []
        self.count, self.seen_at, self.state, self.started_at = 0, 0.0, {}, 0.0
        self.waiting = 0
        self.brought = -1.0              # when the app window was last asked for
        self.doing = ""                  # what its taskbar button was last told
        self.tidied = False              # the browser windows of 1.0 were looked for

    # ---------------------------------------------------------------- what the program asks
    def ask(self, body: dict) -> dict:
        """One request of the program: its news, and (when it says up to where it has read) its next orders."""
        if not isinstance(body, dict):
            raise ValueError("Invalid request.")
        with self.changed:
            self.seen_at = self.clock()
            if isinstance(body.get("state"), dict):
                self.state = body["state"]
                self._kept()
                self.changed.notify_all()
                if not self.tidied and self.main_open():
                    self.tidied = True
                    from jcc import shutdown
                    threading.Thread(target=shutdown.close_browser_windows, args=(self.cfg,), name="old-windows", daemon=True).start()
        after = body.get("after")
        if not isinstance(after, int) or isinstance(after, bool):
            return {"ok": True}
        wait = body.get("wait")
        until = time.monotonic() + (min(max(float(wait), 0.0), 25.0) if isinstance(wait, (int, float)) and not isinstance(wait, bool) else 0.0)
        with self.changed:
            self.waiting += 1
            try:
                while not (found := self._after(after)):
                    left = until - time.monotonic()
                    if left <= 0 or not self.changed.wait(left):
                        found = self._after(after)
                        break
            finally:
                self.waiting -= 1
                self.seen_at = self.clock()
        return {"commands": found}

    def _after(self, after: int) -> list[dict]:
        now = self.clock()
        self.orders = [row for row in self.orders if now - row[1] < FRESH]
        return [{**order, "n": n} for n, _, order in self.orders if n > after]

    def _kept(self) -> None:
        """Where the app window is, so that it opens there next time (the file jcc/placement.py keeps)."""
        from jcc import placement
        box = (self.state.get("main") or {}).get("box") if isinstance(self.state.get("main"), dict) else None
        if isinstance(box, dict) and box != getattr(self, "_box", None):
            self._box = box
            try:
                placement.remember(self.cfg, box)
            except (ValueError, OSError):
                pass

    # ---------------------------------------------------------------- what the service asks
    def alive(self) -> bool:
        return self.waiting > 0 or self.clock() - self.seen_at < QUIET and bool(self.state)

    def tell(self, do: str, wake: bool = True, **more) -> bool:
        """Give it an order; started first (with no window) when it is not running. False: it is not there to take it."""
        if not self.alive():
            if not wake or not self.wake():
                return False
        with self.changed:
            if do == "main":
                self.brought = self.clock()
            self.count += 1
            self.orders.append((self.count, self.clock(), {"do": do, **more}))
            self.changed.notify_all()
        return True

    def wake(self) -> bool:
        with self.changed:
            if self.clock() - self.started_at < 15:
                return True                             # on its way
            self.started_at = self.clock()
        if self.start_program():
            return True
        with self.changed:
            self.started_at = 0.0
        return False

    def part(self, name: str) -> dict:
        found = self.state.get(name) if self.waiting or self.clock() - self.seen_at < QUIET else None
        return found if isinstance(found, dict) else {}

    def main_open(self) -> bool:
        return self.part("main").get("open") is True

    def main_focused(self) -> bool:
        return self.part("main").get("focused") is True

    def main_shown(self) -> bool:
        """Open and not minimised. (Whether other windows lie over it is not known here.)"""
        return self.main_open() and self.part("main").get("shown") is not False

    def work(self, doing: str) -> None:
        """For the taskbar button or the Dock: "busy", "ask" (it needs an answer) or ""."""
        if doing != self.doing and self.alive():
            self.doing = doing
            self.tell("work", wake=False, state=doing)

    def full(self, on: bool) -> bool:
        return self.main_open() and self.tell("full", wake=False, on=bool(on))


class Panel:
    """The small window: a spoken conversation, or JARVIS at work, while the app window is out of sight (jcc/glance.py)."""
    KIND, KEPT, WORKS = "mini", "listening-window.json", True

    def __init__(self, cfg, shell: Shell):
        self.cfg, self.shell = cfg, shell
        self.wanted = False
        self.told = (0.0, None)
        self.loose = False                  # presses go through it
        self.gap = self._kept_gap()

    # ---------------------------------------------------------------- where its owner put it
    def _kept_gap(self) -> list[int] | None:
        try:
            saved = json.loads((self.cfg.state_dir / self.KEPT).read_text("utf-8"))
            gap = [saved["right"], saved["bottom"]]
            return gap if self._sound(gap) else None
        except (OSError, ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def _sound(gap) -> bool:
        return isinstance(gap, list) and len(gap) == 2 and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 8000 for v in gap)

    def placed(self) -> None:
        """The program says where the panel was let go: kept, so it comes back there."""
        gap = self.shell.state.get("gap")
        if self._sound(gap) and gap != self.gap:
            self.gap = gap
            try:
                from jcc.vault import atomic_write
                atomic_write(self.cfg.state_dir / self.KEPT, json.dumps({"right": gap[0], "bottom": gap[1]}))
            except OSError:
                pass

    # ---------------------------------------------------------------- the same names as jcc/mini.py Mini
    def alive(self) -> bool:
        return self.shell.part(self.KIND).get("alive") is True

    @property
    def starting(self) -> bool:
        return not self.alive() and self.shell.clock() - self.told[0] < 30

    def shown(self) -> bool:
        return self.shell.part(self.KIND).get("shown") is True

    def _tell(self, do: str, wake: bool = True, **more) -> bool:
        self.told = (self.shell.clock(), do)
        return self.shell.tell(do, wake=wake, kind=self.KIND, gap=self.gap, **more)

    def ensure(self) -> bool:
        if self.alive() or self.starting:
            return True
        return self._tell("ensure")

    @staticmethod
    def _front() -> list[int] | None:
        """The middle of the window in use (Windows): the panel comes up on that screen."""
        if system.kind() != "windows" or os.environ.get("JCC_NO_WINDOW_FIND"):
            return None
        try:
            import ctypes
            from ctypes import wintypes
            user32, box = ctypes.windll.user32, wintypes.RECT()
            user32.GetForegroundWindow.restype = ctypes.c_void_p
            before = None
            user32.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
            user32.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
            before = user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))        # (real pixels, whatever the scaling)
            try:
                if not user32.GetWindowRect(ctypes.c_void_p(user32.GetForegroundWindow()), ctypes.byref(box)):
                    return None
            finally:
                if before:
                    user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(before))
            return [(box.left + box.right) // 2, (box.top + box.bottom) // 2]
        except (OSError, AttributeError):
            return None

    def show(self) -> None:
        self.wanted = True
        at, do = self.told
        if self.shown() or (do == "show" and self.shell.clock() - at < 3):
            return                                      # (asked again and again while a conversation lasts)
        self._tell("show", at=self._front())

    def hide(self, now: bool = False) -> None:
        """now: at once, without the moment it takes to fade."""
        if not self.wanted and (not self.shown() or self.told[1] == "hide" and self.shell.clock() - self.told[0] < 3):
            return
        self.wanted = False
        self._tell("hide", wake=False, now=now)

    def through(self, on: bool) -> None:
        """While JARVIS presses in other programs, a press on this window reaches what is under it."""
        if on != self.loose:
            self.loose = on
            self.shell.tell("through", wake=False, on=on)

    def drag(self) -> bool:
        return self.shown() and self._tell("drag", wake=False)

    def close(self) -> None:
        """JARVIS is ending: its small windows go. (The program itself ends when nothing answers it any more.)"""
        self.hide()


class Bar(Panel):
    """The Chat bar."""
    KIND, KEPT, WORKS = "bar", "chat-bar.json", False

    def show(self) -> None:
        self.wanted = True
        self._tell("show", at=self._front())

    def toggle(self) -> bool:
        if self.shown() and self.shell.part(self.KIND).get("focused") is True:
            self.hide()
            return False
        self.show()
        return True

    def resize(self, high) -> None:
        try:
            high = int(high)
        except (TypeError, ValueError):
            return
        self._tell("size", wake=False, high=max(60, min(460, high)))

    def drag(self) -> bool:
        return False
