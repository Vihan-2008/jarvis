"""Any app of this PC as a panel in Talk: "open Spotify as a panel", "pull up Notepad".

The app keeps its own window; it is only held over the panel's place (jcc/appkeep.py, a program of its own, does that and
gives the window back as it was, also when JARVIS is ended). This side finds the app's window or opens the app, passes on
where the panel is (jcc/static/nova-apps.js tells it), and says in one sentence when an app cannot be held. It is then
simply open in its own window. An app is never closed from here.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time

from jcc import system
from jcc.config import ROOT

OPENING = 15.0          # seconds an app has to show its window
ASKED = 8.0             # seconds JARVIS's own window has to come up and ask for it
YOUNG = 12.0            # a window that closes this soon after its app was opened was an opening picture: the real one is looked for...
AFTER = 5.0             # ... this long
ENDED = 1.5             # ... or this long when its program has ended too: then it was most likely closed by hand
MOST = 4
WHY = {"admin": "{app} runs as administrator, so Windows does not let me hold it. It is open in its own window.",
       "size": "{app} does not get small enough for a panel, so it is open in its own window.",
       "late": "I could not find the window of {app} in time, so it opens in its own window.",
       "stuck": "{app} would not stay in a panel, so it is open in its own window.",
       "window": "I can only hold an app in my own window on Windows, so {app} is open in its own window.",
       "mac": "I cannot hold an app in a panel on a Mac yet, so {app} is open beside me."}


def which(names: list) -> str:
    """What to say when it cannot be told which of the apps held is meant."""
    return f"{' and '.join(names)} are both open in panels" if len(names) == 2 else f"{', '.join(names[:-1])} and {names[-1]} are open in panels"


class AppPanels:
    """act(kind, value): jcc/quick.py's way of starting things. apps: the installed apps. host(): the number of JARVIS's own
    window, 0 when it has none that can hold an app."""
    def __init__(self, cfg, emit, apps, act, host, keeper=None, windows=None, clock=time.monotonic):
        self.cfg, self.emit, self.apps, self.act, self.host, self.clock = cfg, emit, apps, act, host, clock
        self.note = cfg.state_dir / "app-panels.json"
        self.start_keeper = keeper or self._start
        self.windows = windows
        self.show = lambda: None                    # brings JARVIS's own window up (jcc/gui.py)
        self.lock = threading.RLock()
        self.change = threading.Condition(self.lock)
        self.rows: dict[str, dict] = {}             # the panels: {"id", "app", "window", "state", "frame", "show", "n"}
        self.keeper = None
        self.front = False                          # one of the apps held is the window in use
        self.recent: list[int] = []                 # the windows in use while apps are held, the last one first (never JARVIS's own)
        self.wanted: tuple[str, float] | None = None
        self.asked_in: dict[str, tuple] = {}       # app -> (what corrects the chat it was asked for in, when)
        self.failed: dict[str, tuple] = {}         # app -> (why it could not be held, when)

    # ------------------------------------------------------------------ which app
    def known(self, name: str):
        """(the app's name, how it is started) for what somebody calls it; None when no such app is here. Nothing is started."""
        from jcc import quick
        low = re.sub(r"^(?:the|my) | (?:app|application|program|window)$", "", " ".join(str(name).lower().split()))
        if not low or len(low) > 60 or low == "jarvis":
            return None
        if low in quick.BUILT_IN and system.kind() == "windows":
            return low.title(), lambda: self.act("run", quick.BUILT_IN[low])
        found = self.apps.find(low)
        if found:
            return self.apps.shown(found[0]), lambda: self.act("app", found[1])
        if low in quick.FALLBACK and quick.built_in_here(quick.FALLBACK[low]):
            return low.title(), lambda: self.act("run", quick.FALLBACK[low])
        return None

    # ------------------------------------------------------------------ asked for
    def open(self, name: str) -> str:
        """Have the window put a panel up for it. Returns what to say: "" when the panel comes, or why the app is simply open."""
        app = self.known(name)
        if not app:
            raise ValueError(f"I did not find an app called {str(name)[:60]} on this {system.computer()}.")
        if system.kind() != "windows" or not self.host_can():
            app[1]()
            return WHY["mac" if system.kind() == "mac" else "window"].format(app=app[0])
        with self.lock:
            asked = self.wanted = (app[0], self.clock())
            self.failed.pop(app[0], None)
            self.asked_in.pop(app[0], None)
        self.show()
        self.emit("app", do="open", app=app[0])
        threading.Thread(target=self._unanswered, args=(asked, app), name="app-panel-wait", daemon=True).start()
        return ""

    def kept(self, app: str, correct) -> None:
        """The chat says that this app is opening as a panel. correct(text) puts it right if that does not come true."""
        with self.lock:
            text, at = self.failed.pop(app, ("", 0.0))
            if not text or self.clock() - at > OPENING:        # (else it had failed before the chat was written)
                self.asked_in[app], text = (correct, self.clock()), ""
        if text:
            correct(text)

    def _untrue(self, app: str, text: str) -> None:
        with self.lock:
            correct, at = self.asked_in.pop(app, (None, 0.0))
            if not correct:
                self.failed[app] = (text, self.clock())
        if correct and self.clock() - at < 2 * OPENING:
            threading.Thread(target=correct, args=(text,), name="app-panel-chat", daemon=True).start()

    def host_can(self) -> bool:
        return self.host() != 0

    def _unanswered(self, asked, app) -> None:
        """JARVIS's window never asked for the app (it did not open, say): the app is opened all the same."""
        with self.change:
            self.change.wait_for(lambda: self.wanted is not asked, ASKED)
            if self.wanted is not asked:
                return
            self.wanted = None
        try:
            app[1]()
            self._untrue(app[0], WHY["window"].format(app=app[0]))
        except (OSError, ValueError):
            self._untrue(app[0], f"{app[0]} could not be opened.")

    def told(self, body: dict) -> dict:
        """What JARVIS's window says about its panels."""
        do, ident = body.get("do"), str(body.get("id") or "")[:80]
        if do == "fresh":                               # (a page that has just loaded has no panels: nothing stays held for the one before it)
            for row in self.live():
                self.give(row["id"], "behind")
            return {"ok": True}
        if do == "wanted":
            with self.lock:
                return {"wanted": self.wanted[0] if self.wanted and self.clock() - self.wanted[1] < ASKED else ""}
        if do == "want":
            return self._want(ident, str(body.get("app") or "")[:80])
        with self.lock:
            row = self.rows.get(ident)
        if not row:
            return {"ok": False}
        if do == "frame":
            frame, n = body.get("frame"), body.get("n")
            if not (isinstance(frame, list) and len(frame) == 4 and all(isinstance(one, int) and not isinstance(one, bool) and -20000 < one < 20000 for one in frame) and frame[2] > 0 and frame[3] > 0 and isinstance(n, int)):
                raise ValueError("Invalid request.")
            with self.change:
                if n <= row["n"]:
                    return {"ok": True}                 # (an older place that came late)
                row.update(frame=frame, show=body.get("show") is True, n=n)
                self.change.notify_all()
                if row["state"] == "held":
                    self._tell(do="frame", id=ident, frame=frame, show=row["show"])
            return {"ok": True}
        if do == "give":
            self.give(ident, "front" if body.get("how") == "front" else "behind", "size" if body.get("why") == "size" else "")
            return {"ok": True}
        raise ValueError("Unknown request.")

    def _want(self, ident: str, name: str) -> dict:
        app = self.known(name)
        with self.change:
            self.wanted = None
            self.change.notify_all()
            if not ident or not app:
                raise ValueError(f"I did not find an app called {name[:60]} on this {system.computer()}.")
            row = self.rows.get(ident)
            if row and row["state"] != "over":
                return {"ok": True, "app": app[0], "held": row["state"] == "held" and row.get("seen") is True}
            if len(self.live()) >= MOST + 1:           # (one may be on its way out)
                text = "Four apps are up already. Put one away first."
                self._untrue(app[0], text)
                raise ValueError(text)
            row = self.rows[ident] = {"id": ident, "app": app[0], "window": 0, "state": "finding", "frame": None, "show": False, "n": 0}
        threading.Thread(target=self._bring, args=(row, app[1]), name="app-panel", daemon=True).start()
        return {"ok": True, "app": app[0], "held": False}

    def live(self) -> list[dict]:
        with self.lock:
            return [row for row in self.rows.values() if row["state"] != "over"]

    def meant(self) -> dict:
        """JARVIS itself is in front, and apps lie over it: which window does its owner mean by "this one"? The one that had
        the keyboard last, whichever lies on top: {"window": its number}. {"ask": [names]} when that cannot be told, so that
        nothing is ever pressed or typed in the wrong one. {} when no app is held where it can be seen."""
        with self.lock:
            held = {row["window"]: row for row in self.rows.values() if row["state"] == "held" and row["window"]}
            recent = list(self.recent)
        seen = {window: row["app"] for window, row in held.items() if row.get("show") and row.get("seen")}
        if not seen:
            return {}
        try:
            there = {row["handle"] for row in self._listed() if not row["own"]}
        except Exception:  # noqa: BLE001 - windows that cannot be listed: only the apps held are known
            there = set()
        for window in recent:
            if window in seen or window in there and window not in held and not self.minimised(window):
                return {"window": window}
        return {"window": next(iter(seen))} if len(seen) == 1 else {"ask": sorted(seen.values())}

    @staticmethod
    def minimised(window: int) -> bool:
        from jcc import winctl
        return winctl.minimised(window)

    # ------------------------------------------------------------------ its window
    def _listed(self) -> list[dict]:
        from jcc import arrange
        from jcc.voice_tools import _Windows
        return arrange.listed(self.windows or _Windows())

    def _find(self, app: str, rows: list[dict]) -> dict | None:
        from jcc import arrange
        last = app.lower().split()[-1]               # ("Google Chrome" is the program chrome)
        return arrange.app_window(app, rows, browsers=True) or next((row for row in rows if len(last) > 3 and row["program"].lower() == last), None)

    def _look(self, app: str, before: set, since: float) -> int:
        """The app's window: one with its name, or else a new one of a program that was started for it."""
        rows = [row for row in self._listed() if not row["own"]]
        found = self._find(app, rows)
        if found:
            return found["handle"]
        new = [row["handle"] for row in rows if row["handle"] not in before]
        return next((h for h in new if self._started(h) >= since - 1), 0)

    @staticmethod
    def _started(handle: int) -> float:
        """When the program of this window was started (seconds, as time.time()). 0 when that cannot be told."""
        try:
            from jcc import winctl
            import ctypes
            from ctypes import wintypes
            kernel = ctypes.WinDLL("kernel32")
            kernel.OpenProcess.restype, kernel.CloseHandle.argtypes = ctypes.c_void_p, [ctypes.c_void_p]
            kernel.GetProcessTimes.argtypes = [ctypes.c_void_p] * 5
            process = kernel.OpenProcess(0x1000, False, winctl.process_of(handle))
            if not process:
                return 0.0
            times = [wintypes.FILETIME() for _ in range(4)]
            ok = kernel.GetProcessTimes(process, *(ctypes.addressof(one) for one in times))
            kernel.CloseHandle(process)
            return (times[0].dwHighDateTime << 32 | times[0].dwLowDateTime) / 1e7 - 11644473600 if ok else 0.0
        except (AttributeError, OSError):
            return 0.0

    @staticmethod
    def _process(window: int) -> int:
        try:
            from jcc import winctl
            return winctl.process_of(window)
        except (AttributeError, OSError):
            return 0

    @staticmethod
    def _running_still(row: dict) -> bool:
        time.sleep(0.4)                                 # (a program that is closing takes a moment)
        return bool(system.program_of(row.get("pid") or 0))

    def _bring(self, row: dict, start, again: bool = False) -> None:
        """Find the app's window, or open the app and wait for it; then hold it as soon as the panel is there."""
        try:
            before, since = {one["handle"] for one in self._listed()}, time.time()
            there = self._find(row["app"], [one for one in self._listed() if not one["own"]])
            window = there["handle"] if there else 0
            if not window and not again:
                row["mine"] = True
                start()
            until, steady = self.clock() + ((AFTER if self._running_still(row) else ENDED) if again else OPENING), 0
            while not (window and (there or steady >= 3)):       # (a new window stays a moment before it is taken: opening pictures come and go)
                if row["state"] == "over":
                    return
                if self.clock() > until:
                    return self._over(row, "" if again else "late")
                time.sleep(0.12)
                now = self._look(row["app"], before, since)
                steady = steady + 1 if now and now == window else 0
                window = now
            with self.change:
                self.change.wait_for(lambda: row["frame"] or row["state"] == "over", 6)
                host = self.host()
                if row["state"] == "over":
                    return
                if not row["frame"] or not host:
                    return self._over(row, "window")
                row.update(window=window, pid=self._process(window), state="held", at=self.clock(), seen=False)
                told = self._tell(do="hold", id=row["id"], window=window, host=host, frame=row["frame"], show=row["show"])
            if not told:
                self._over(row, "stuck")
        except (OSError, ValueError) as problem:
            self._over(row, "late", str(problem) if isinstance(problem, ValueError) else "")

    def _over(self, row: dict, why: str = "", text: str = "") -> None:
        """This panel is done with. With a reason, its owner is told, and the app is brought up where it can be seen."""
        with self.change:
            if row["state"] == "over":
                return
            row["state"] = "over"
            self.rows.pop(row["id"], None)
            self.recent = [one for one in self.recent if one != row["window"]] if self.rows else []
            self.change.notify_all()
        text = text or (WHY[why].format(app=row["app"]) if why else "")
        self.emit("app", do="gone", id=row["id"], text=text)
        if text:
            self._untrue(row["app"], text)
        if why and row["window"]:
            self._bring_up(row["window"])

    def _bring_up(self, window: int) -> None:
        from jcc import winctl
        if not os.environ.get("JCC_NO_SCREEN") and winctl.exists(window):
            winctl.focus(window)

    def give(self, ident: str, how: str = "behind", why: str = "") -> None:
        with self.change:
            row = self.rows.get(ident)
            if not row or row["state"] == "over":
                return
            row["how"], row["why"] = how, why
            if row["state"] == "held" and self._tell(do="give", id=ident, how="front" if why else how):
                return                                  # (over when the keeper says it has been given back)
        self._over(row, why)

    # ------------------------------------------------------------------ the keeper
    def _start(self):
        from pathlib import Path
        return subprocess.Popen([system.background_python(), "-B", "-m", "jcc.appkeep", str(Path(self.note).resolve())], cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT)},
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", creationflags=system.no_window())

    def put_back(self) -> None:
        """At the start: windows that a JARVIS ended by force could not give back. Nothing is started when there are none."""
        if system.kind() == "windows" and self.note.exists():
            with self.lock:
                self._running()

    def _running(self) -> bool:
        if self.keeper and self.keeper.poll() is None:
            return True
        try:
            self.keeper = self.start_keeper()
        except OSError:
            self.keeper = None
            return False
        threading.Thread(target=self._listen, args=(self.keeper,), name="app-keeper", daemon=True).start()
        return True

    def _tell(self, **order) -> bool:
        with self.lock:
            if order["do"] == "hold" and not self._running() or not self.keeper:
                return False
            try:
                self.keeper.stdin.write(json.dumps(order) + "\n")
                self.keeper.stdin.flush()
                return True
            except (OSError, ValueError):
                return False

    def _listen(self, keeper) -> None:
        try:
            for line in keeper.stdout:
                try:
                    self.heard(json.loads(line))
                except (ValueError, KeyError, TypeError):
                    continue
        except (OSError, ValueError):
            pass
        with self.lock:
            if self.keeper is not keeper:
                return
            self.keeper, self.front, self.recent = None, False, []
            left = [row for row in self.rows.values() if row["state"] == "held"]
        for row in left:                                # it was ended by somebody: the next one puts back what it held
            self._over(row, "stuck")
        if left:
            self.put_back()

    def heard(self, news: dict) -> None:
        what = news.get("e")
        if what == "front":
            self.front = news.get("on") is True
            return
        if what == "used":
            with self.lock:
                window = int(news["window"])
                self.recent = [window] + [one for one in self.recent if one != window][:7]
            return
        with self.lock:
            row = self.rows.get(str(news.get("id") or ""))
        if not row:
            return
        if what == "held":
            row["seen"] = True
            self.emit("app", do="held", id=row["id"])
        elif what == "big":
            self.emit("app", do="big", id=row["id"], least=[int(one) for one in news["least"]][:2])
        elif what in ("max", "asks"):
            self.emit("app", do=what, id=row["id"])
        elif what == "no":
            self._over(row, "admin" if news.get("why") == "admin" else "stuck")
        elif what == "gone":
            why = news.get("why")
            if why == "closed" and row.get("mine") and self.clock() - row.get("at", 0) < YOUNG and not row.get("again"):
                with self.lock:                         # its opening picture went: the window it really has comes now
                    row.update(state="finding", window=0, again=True, seen=False)
                threading.Thread(target=self._bring, args=(row, None, True), name="app-panel", daemon=True).start()
                return
            if why == "given" and row.get("how") == "front" and not row.get("why"):
                self._bring_up(row["window"])
            self._over(row, row.get("why", "") if why == "given" else "stuck" if why in ("stuck", "moving") else "")

    def close(self) -> None:
        """JARVIS is closing: the keeper gives everything back by itself when its input ends."""
        with self.lock:
            keeper, self.keeper = self.keeper, None
        if keeper:
            try:
                keeper.stdin.close()
            except (OSError, ValueError):
                pass
