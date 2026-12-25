"""Launch JARVIS in an app window of its own; run the backend without a console.

The window is JARVIS's own program (jcc/window, started by jcc/shell.py) on Windows and on a Mac. Where this copy does not
have it (from source, on Linux), or it cannot run, the page opens in an app window of Edge, or of a Chromium-family browser."""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from jcc import system
from jcc.config import ROOT, load, not_ours

# A copy that is being tried out runs beside the one in use: JCC_PORT gives it a port of its own, and its helpers (the tray
# icon, the shortcuts, "Hey JARVIS") are left out, because this computer has only one of each.
TRIAL = os.environ.get("JCC_PORT", "")
TRIAL = TRIAL if TRIAL.isdigit() and TRIAL != "8765" else ""
URL = f"http://127.0.0.1:{TRIAL or 8765}/"
MAIN_TITLE = re.compile("^JARVIS \u00b7 Workspace$")     # the app window's own title (jcc/static/desktop.html)


def ready() -> bool:
    """Is JARVIS itself answering on its port? Its page, served by a program of this Windows account: a program of
    another account that got to the port first is not JARVIS, whatever page it shows, and its page is never opened."""
    import http.client
    from urllib.parse import urlparse
    from jcc import peer
    port = urlparse(URL).port or 80
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
    try:
        conn.sock = peer.connect(port)            # (at once when nothing is there, which is so at every start)
        conn.request("GET", "/")
        if peer.answered_by_me(conn.sock.getsockname()[1], port) is False:      # (asked while the connection is open)
            return False
        return b"<title>JARVIS" in conn.getresponse().read(4096)
    except (OSError, http.client.HTTPException, AttributeError):
        return False
    finally:
        conn.close()


def open_window() -> int | None:
    """JARVIS's own window, when one is open (minimised too): its handle. None when there is none, or it cannot be told.
    The tests never look at this PC's real windows (tests/__init__.py)."""
    if os.environ.get("JCC_NO_WINDOW_FIND"):
        return None
    try:
        if system.kind() == "windows":
            import ctypes
            from ctypes import wintypes
            user32, found = ctypes.windll.user32, []

            @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
            def each(handle, _):
                buffer = ctypes.create_unicode_buffer(200)
                user32.GetWindowTextW(handle, buffer, 200)
                if handle and MAIN_TITLE.match(buffer.value) and user32.IsWindowVisible(handle):
                    found.append(int(handle))
                return True

            user32.EnumWindows(each, 0)
            return found[0] if found else None
        from jcc import winctl
        return next((row["handle"] for row in winctl.windows() if MAIN_TITLE.match(row["title"])), None)
    except Exception:  # noqa: BLE001 - when the windows cannot be listed, a window is opened as before
        return None


def _shown_titles() -> list[str]:
    """The titles of this Windows session's top-level windows that are shown (a minimised one is shown, just not on screen)."""
    import ctypes
    from ctypes import wintypes
    user32, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(handle, _):
        if handle and user32.IsWindowVisible(handle):
            buffer = ctypes.create_unicode_buffer(200)
            user32.GetWindowTextW(handle, buffer, 200)
            found.append(buffer.value)
        return True

    if not user32.EnumWindows(each, 0):
        raise OSError("the windows could not be listed")
    return found


def app_window_open(titles=None) -> bool | None:
    """Is JARVIS's app window open right now (minimised counts)? Asked of Windows itself, so the answer is right the moment
    the window is closed, crashes or is ended from Task Manager. The small listening window (jcc/mini.py), which is kept
    ready out of sight, does not count. None when this cannot be told here: not Windows, or the tests, which never look at
    this PC's real windows (tests/__init__.py). titles: tests give the list of window titles."""
    if titles is None:
        if os.environ.get("JCC_NO_WINDOW_FIND") or system.kind() != "windows":
            return None
        titles = _shown_titles
    try:
        return any(MAIN_TITLE.match(title or "") for title in titles())
    except Exception:  # noqa: BLE001 - cannot be told; whoever asks has another way to find out
        return None


def bring_forward(handle: int) -> bool:
    try:
        from jcc import winctl
        return winctl.focus(handle)
    except Exception:  # noqa: BLE001
        return False


def edge_path() -> Path | None:
    candidates = [Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
                  Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Microsoft/Edge/Application/msedge.exe"]
    return next((p for p in candidates if p.exists()), None)


def window_browser() -> Path | None:
    """The browser that shows the app in a window of its own: Edge on Windows, as always; elsewhere the best
    Chromium-family browser found (Chrome, Edge, Brave, Chromium). None when there is none: the default browser is used."""
    if system.kind() == "windows":
        return edge_path()
    found = system.browsers()
    return Path(found[0]) if found else None


def tell(text: str, run=None) -> None:
    """Show the owner a sentence when the app could not start: a message box on Windows, an alert on a Mac. The text
    is handed to AppleScript as an argument, never written into its source, so nothing in it can run."""
    run = run or subprocess.run
    print(text, flush=True)
    if system.kind() == "windows":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "JARVIS", 0x10)
    elif system.kind() == "mac":
        try:
            run(["osascript", "-e", "on run argv", "-e", "display alert \"JARVIS\" message (item 1 of argv) as critical",
                 "-e", "end run", text], capture_output=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            pass


# Every part JARVIS starts here runs on its own (in a session of its own, off Windows). On a Mac, JARVIS.app's launcher
# is a job of macOS's own, and when the launcher has done its work and ends, macOS ends everything still in the
# launcher's group with it: opened from its icon, JARVIS's service stopped a moment after it had started, and the
# window could not connect (opened from Terminal it kept running). Windows needs nothing: its programs run on.
def _alone() -> dict:
    return {"creationflags": system.no_window(), **system.own_group()}


def _helper(python: str, module: str, cfg, log_name: str, env: dict) -> None:
    with (cfg.state_dir / log_name).open("a", encoding="utf-8") as log:
        subprocess.Popen([python, "-m", module], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **_alone())


def _helpers(python: str, cfg, env: dict) -> None:
    """JARVIS's background helpers: the history and memory keepers, the maintenance round, and the tray (Windows: the
    icon and Ctrl+Alt+J; a Mac: the helper that listens for "Hey JARVIS"). Each exits at once if a copy already runs."""
    if TRIAL:
        return
    _helper(python, "jcc.local_history", cfg, "local-history.log", env)
    _helper(python, "jcc.cloud_memory", cfg, "cloud-memory.log", env)
    _helper(python, "jcc.maintenance", cfg, "maintenance.log", env)
    if system.kind() in ("windows", "mac"):
        _helper(python, "jcc.tray", cfg, "tray.log", env)


def _window_command(cfg, browser: Path, listen: bool) -> list[str]:
    from jcc import placement                # the size and place it had last time, made to fit this screen
    return [str(browser), "--app=" + URL + ("?listen" if listen else ""), *placement.profile(cfg, URL), *placement.arguments(cfg, full=not listen)]


def launcher() -> str:
    """The program that started this one (Windows: its file name, such as explorer.exe), or "" when it has already
    ended or cannot be read. Kept with each start, so that a JARVIS that started when nobody opened it can be traced."""
    if system.kind() != "windows":
        return ""
    try:
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.windll.kernel32
        kernel32.OpenProcess.restype = wintypes.HANDLE
        handle = kernel32.OpenProcess(0x1000, False, os.getppid())       # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            size = wintypes.DWORD(1024)
            buffer = ctypes.create_unicode_buffer(1024)
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return ""
            return Path(buffer.value).name
        finally:
            kernel32.CloseHandle(handle)
    except Exception:  # noqa: BLE001 - only a note; never in the way of starting
        return ""


def _timed(cfg, **marks) -> None:
    """How long the last starts took (launch-times.jsonl, the last 30): what to look at when starting feels slow."""
    import json
    path = cfg.state_dir / "launch-times.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-29:] if path.exists() else []
        lines.append(json.dumps({"at": round(time.time()), **{k: round(v, 2) if isinstance(v, float) else v for k, v in marks.items()}}))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def where() -> str:
    """What the app window's program asks when its owner opened it directly: which settings folder, and which port."""
    import json
    from urllib.parse import urlparse
    cfg = load()
    if not_ours(cfg):
        return json.dumps({"refused": not_ours(cfg)})
    return json.dumps({"state": str(cfg.state_dir), "port": urlparse(URL).port or 8765})


def _app_window(cfg, listen: bool, *more: str):
    """JARVIS's own program, started (or, when it runs, told to come to the front). None when this copy has none."""
    from urllib.parse import urlparse
    from jcc import shell
    return shell.launch(cfg, urlparse(URL).port or 8765, *(["--listen"] if listen else []), *more)


def _held(program, wait: float = 2.5) -> bool:
    """Did JARVIS's own program take the window? It ends at once, and well, when another one of it already runs; one that
    ends with an error could not start here, and the browser window is used instead."""
    if program is None:
        return False
    try:
        return program.wait(timeout=wait) == 0
    except subprocess.TimeoutExpired:
        return True


def main(background: bool = False, listen: bool = False, service: bool = False) -> int:
    """background: no window. service: asked by JARVIS's own program, which has the window already and says itself what
    went wrong; 3 tells it that an update is being installed (which opens JARVIS again)."""
    began = time.monotonic()
    by = launcher()
    cfg = load()
    refused = not_ours(cfg)
    if refused:
        if sys.stdout is None and not (background or service):      # (opened from an icon: there is no terminal to say it in)
            tell(refused)
        else:
            print(refused, flush=True)
        return 1
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT)
    python = system.background_python()
    cold = window = None
    if ready():
        _helpers(python, cfg, env)
    else:
        # A signed update that was fetched in the background is installed now, before anything of JARVIS runs: the
        # install helper (jcc/update_helper.py) installs it and starts JARVIS again the way it was asked to start.
        try:
            from jcc import updates
            background = background and not updates.pressed_in_window(cfg)
            if updates.running(cfg):               # opened again while it updates: a second updater would stop the first
                if not background:
                    updates.opened_meanwhile(cfg, "listen" if listen else "window")
                return 3 if service else 0
            if updates.install_at_start(cfg):
                updates.start_install(cfg, start="background" if background else "listen" if listen else "window")
                return 3 if service else 0
        except Exception:  # noqa: BLE001 - an update that cannot be started now must never keep JARVIS from starting
            pass
        # Starting from cold (after the computer starts, or after JARVIS was quit) is mostly waiting for the disk. So the
        # service starts first and alone; the helpers follow once it answers. (Starting the window's browser meanwhile,
        # with no window, was tried: that browser then stays running after the window is closed.)
        with (cfg.state_dir / "service.log").open("a", encoding="utf-8") as log:
            started = subprocess.Popen([python, "-m", "jcc", "gui", "--no-browser", *(["--port", TRIAL] if TRIAL else [])], cwd=ROOT,
                             env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **_alone())
        if not (background or service):           # its window comes up at once and says that JARVIS is starting
            window = _app_window(cfg, listen, "--service-starting")
        # (Its first start on a new computer takes longest: Python prepares every file of the app once.)
        deadline, ended = time.monotonic() + 60, False
        while not ready():
            if not ended and started.poll() is not None:       # it gave up at once: only another JARVIS that is just starting is waited for
                ended, deadline = True, min(deadline, time.monotonic() + 8)
            if time.monotonic() > deadline:
                _timed(cfg, failed=True, waited=time.monotonic() - began, by=by)
                if not (background or service or window):
                    tell(f"Could not start JARVIS. See {cfg.state_dir / 'service.log'}")
                return 1
            time.sleep(0.05)
        cold = time.monotonic() - began
        _helpers(python, cfg, env)
    if background or service:
        if cold is not None:
            _timed(cfg, service=cold, by=by, mode="background" if background else "app")
        return 0
    # One JARVIS window: opened again, the window that is open comes to the front (and listens, when that was asked).
    # JARVIS's own program sees to that itself; a Mac does not pass on to a running app that it should listen.
    if _held(window, wait=0.05) or _held(_app_window(cfg, listen)):
        if cold is not None:
            _timed(cfg, service=cold, window=time.monotonic() - began, by=by, mode="listen" if listen else "window")
        elif listen and system.kind() == "mac":
            from jcc import tray
            tray.ask_service(cfg, "listen")
        return 0
    handle = open_window()
    if handle:
        bring_forward(handle)
        if listen:
            from jcc import tray
            tray.ask_service(cfg, "listen")
        return 0
    browser = window_browser()
    if browser:
        subprocess.Popen(_window_command(cfg, browser, listen), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, env=system.browser_env(), **system.own_group())
        if cold is not None:
            _timed(cfg, service=cold, window=time.monotonic() - began, by=by, mode="listen" if listen else "window")
    else:
        import webbrowser
        webbrowser.open(URL)
    return 0

if __name__ == "__main__":
    if "--where" in sys.argv:
        print(where())
        raise SystemExit(0)
    raise SystemExit(main("--background" in sys.argv, "--listen" in sys.argv, "--service" in sys.argv))
