"""Quit JARVIS completely, from its tray icon (on a Mac, its icon in the menu bar): the service, every background helper, the jobs and agents they started,
JARVIS's own browser windows, and last the tray helper itself.

Only this copy of JARVIS is ended: its Python programs (`-m jcc...` run by this copy's own Python), whatever owns its
port, and the browser windows that use a profile inside its own data folder. Another JARVIS on the same computer (a
development copy) is left alone. Coding jobs that are stopped this way carry on by themselves at the next start
(jcc/resilience.py).
"""
from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from jcc import system
from jcc.config import ROOT

PORT = 8765


def running_jobs(cfg) -> int:
    """How many coding jobs are running now (their notes in the vault say so)."""
    from jcc.vault import parse_frontmatter
    folder = Path(cfg.vault) / "Jobs"
    count = 0
    for path in folder.glob("*.md") if folder.is_dir() else []:
        try:
            fm, _ = parse_frontmatter(path.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        count += fm.get("status") == "running"
    return count


def processes(run=None) -> list[dict]:
    """Every process on this computer: pid, ppid, name, exe and command line."""
    run = run or subprocess.run
    if system.kind() != "windows":
        return _unix_processes(run)
    # (Said as UTF-8: in the old code page of a Windows console a curly quotation mark in any program's command line
    # becomes a plain one, the list can then not be read, and Quit used to end nothing.)
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine | "
              "ConvertTo-Json -Compress")
    try:
        done = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=60, creationflags=system.no_window())
        rows = json.loads((done.stdout or "").lstrip("\ufeff"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return _asked_of_windows()                      # (PowerShell could not say, or said something that cannot be read)
    rows = rows if isinstance(rows, list) else [rows]
    return [{"pid": int(r.get("ProcessId") or 0), "ppid": int(r.get("ParentProcessId") or 0), "name": str(r.get("Name") or ""),
             "exe": str(r.get("ExecutablePath") or ""), "cmd": str(r.get("CommandLine") or "")} for r in rows if isinstance(r, dict)]


def _asked_of_windows() -> list[dict]:
    """The same from Windows itself, without PowerShell. It does not tell the command lines, so `ours` goes by where a
    program lies: JARVIS's own Python and its window program are in this copy's own folder."""
    try:
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t), ("module", wintypes.DWORD),
                        ("threads", wintypes.DWORD), ("ppid", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD), ("name", wintypes.WCHAR * 260)]
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateToolhelp32Snapshot.restype = kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        snapshot = kernel32.CreateToolhelp32Snapshot(2, 0)                       # TH32CS_SNAPPROCESS
        if not snapshot or snapshot == wintypes.HANDLE(-1).value:
            return []
        found, entry = [], Entry(size=ctypes.sizeof(Entry))
        own = os.path.normcase(str(ROOT / "runtime")) + os.sep
        try:
            more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while more:
                exe, size = ctypes.create_unicode_buffer(1024), wintypes.DWORD(1024)
                handle = kernel32.OpenProcess(0x1000, False, entry.pid)          # PROCESS_QUERY_LIMITED_INFORMATION
                if handle:
                    if not kernel32.QueryFullProcessImageNameW(handle, 0, exe, ctypes.byref(size)):
                        exe.value = ""
                    kernel32.CloseHandle(handle)
                found.append({"pid": int(entry.pid), "ppid": int(entry.ppid), "name": entry.name, "exe": exe.value, "cmd": "",
                              "ours": os.path.normcase(exe.value).startswith(own)})
                more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
        finally:
            kernel32.CloseHandle(snapshot)
        return found
    except (OSError, AttributeError, ValueError):
        return []


def _unix_processes(run) -> list[dict]:
    """The same on a Mac (and Linux). `ours`: a JARVIS program that runs in this copy's own folder. (A Mac's Python can
    start itself again under another path, so its path does not always say which copy it belongs to; its folder does.)"""
    def table(what: str) -> dict[int, tuple[int, str]]:
        try:
            told = run(["ps", "-axww", "-o", f"pid=,ppid=,{what}="], capture_output=True, text=True, errors="replace", timeout=30).stdout or ""
        except (OSError, subprocess.SubprocessError):
            return {}
        rows = (line.split(None, 2) for line in told.splitlines())
        return {int(r[0]): (int(r[1]), r[2]) for r in rows if len(r) == 3 and r[0].isdigit() and r[1].isdigit()}
    from jcc.update_helper import _cwd
    programs, found = table("comm"), []
    for pid, (ppid, command) in table("command").items():
        exe = programs.get(pid, (0, ""))[1]
        found.append({"pid": pid, "ppid": ppid, "name": os.path.basename(exe), "exe": exe, "cmd": command,
                      "ours": " -m jcc" in command and _cwd(pid, run) == str(ROOT)})
    return found


def port_owner(port: int = PORT, run=None) -> int:
    run = run or subprocess.run
    if system.kind() != "windows":
        try:
            told = run(["lsof", "-nP", "-t", f"-iTCP:{int(port)}", "-sTCP:LISTEN"], capture_output=True, text=True, timeout=30).stdout
            return int((told or "0").split()[0])
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            return 0
    script = f"(Get-NetTCPConnection -LocalPort {int(port)} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess"
    try:
        done = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True,
                   timeout=30, creationflags=system.no_window())
        return int((done.stdout or "0").strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def _same(a: str, b: str) -> bool:
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def targets(rows: list[dict], pythons: list[str], state_dir: Path, service: int, me: int, window: str = "") -> list[int]:
    """The processes to end, the service first: this copy's `-m jcc` programs, the port's owner, JARVIS's browser
    windows (its own program, `window`, or the browser that stands in for it), and everything any of them started. Never `me` nor what `me` started (the tray quitting may itself have been
    started by the service: ending the service alone, not its whole tree, leaves the tray running to finish)."""
    by_pid = {r["pid"]: r for r in rows}
    bundle = window.partition(".app/Contents/")[0] + ".app/Contents/" if ".app/Contents/" in window else ""      # (a Mac: the program's helpers are in it)
    folder = os.path.normcase(str(state_dir))
    roots = []
    if service and service in by_pid:
        roots.append(service)
    for r in rows:
        ours = (" -m jcc" in r["cmd"] and any(_same(r["exe"], p) for p in pythons)) \
            or r.get("ours") is True \
            or (r["name"].lower() == "msedge.exe" and folder in os.path.normcase(r["cmd"])) \
            or f"--user-data-dir={state_dir}/" in r["cmd"] \
            or _same(r["exe"], window) or bool(bundle) and r["cmd"].startswith(bundle)
        if ours and r["pid"] not in roots:
            roots.append(r["pid"])
    children: dict[int, list[int]] = {}
    for r in rows:
        children.setdefault(r["ppid"], []).append(r["pid"])
    order, seen = [], set()
    for root in roots:
        stack = [root]
        while stack:
            pid = stack.pop()
            if pid in seen or pid == me:               # (not this process, nor what it started: it ends by itself)
                continue
            seen.add(pid)
            order.append(pid)
            stack.extend(children.get(pid, []))
    return order


def _end(pids: list[int], seconds: float = 3.0, kill=None, pause=time.sleep) -> None:
    """End these on a Mac or Linux: each is asked to stop, and what has not after a few seconds is ended."""
    kill = kill or os.kill
    left = list(pids)
    for sign in (signal.SIGTERM, 0, getattr(signal, "SIGKILL", signal.SIGTERM)):
        for _ in range(int(seconds / 0.2) if sign == 0 else 1):
            still = []
            for pid in left:
                try:
                    kill(pid, sign)
                    still.append(pid)
                except OSError:                        # (it has ended)
                    pass
            left = still
            if not left:
                return
            if sign == 0:
                pause(0.2)


BROWSER_WINDOWS = ("window-profile", "listening-window-profile", "chat-bar-profile")     # what JARVIS's windows were shown in up to 1.0


def left_over(rows: list[dict], state_dir: Path) -> list[int]:
    """The browsers that show JARVIS's windows of 1.0: known by their profile, a folder in JARVIS's own settings folder.
    Nobody's everyday browser ever runs with one of these."""
    found = []
    for r in rows:
        cmd = os.path.normcase(r["cmd"])
        if "--type=" not in cmd and any(re.search(re.escape(os.path.normcase(f"--user-data-dir={Path(state_dir) / name}")) + r"(?=[\"\s]|$)", cmd)
                                        for name in BROWSER_WINDOWS):
            found.append(r["pid"])
    return found


def close_browser_windows(cfg, run=None, listing=None, end=None, pause=time.sleep) -> list[int]:
    """After an update from 1.0: its window, in Edge or Chrome, is still there, and may show only that the page could not
    be reached. Closed once JARVIS's own window is open. Returns the pids. (Costs nothing when none of these browsers runs.)"""
    run = run or subprocess.run
    if not any(os.path.lexists(cfg.state_dir / name / lock) for name in BROWSER_WINDOWS for lock in ("lockfile", "SingletonLock")):
        return []
    found = left_over((listing or processes)(run), cfg.state_dir)
    if system.kind() != "windows":
        (end or _end)(found)
        return found
    for force in ([], ["/F"]):                         # asked to close, as its own X would; ended when it does not
        for pid in found:
            try:
                run(["taskkill", "/PID", str(pid), "/T", *force], capture_output=True, timeout=30, creationflags=system.no_window())
            except (OSError, subprocess.SubprocessError):
                pass
        if found and not force:
            pause(3)
    return found


def still_there(ended: list[int], run=None, owner=None, listing=None) -> bool:
    """Does JARVIS still run after it was ended? (Its service still holds its port, or one of these programs is left.)"""
    if (owner or port_owner)(PORT, run):
        return True
    if system.kind() == "windows":
        left = {r["pid"] for r in (listing or _asked_of_windows)()}
        return any(pid in left for pid in ended)
    return False                                        # (_end has already made sure of each)


def quit_for_sure(cfg, quit=None, there=None, pause=time.sleep) -> bool:
    """End JARVIS, look whether it is gone, and try once more when it is not. False: something of it would not end."""
    for _ in range(2):
        ended = (quit or quit_all)(cfg)
        for _ in range(12):                             # (Windows takes a moment to clear a program that was ended)
            if not (there or still_there)(ended):
                return True
            pause(0.25)
    return False


def quit_all(cfg, me: int | None = None, run=None, listing=None, owner=None) -> list[int]:
    """End this copy of JARVIS. Returns the pids that were ended. The caller (the tray) ends itself after."""
    run = run or subprocess.run
    me = os.getpid() if me is None else me
    quiet = Path(system.background_python())
    pythons = [str(quiet), str(quiet.with_name("python.exe")), str(quiet.with_name("pythonw.exe"))]
    rows = (listing or processes)(run)
    service = (owner or port_owner)(PORT, run)
    from jcc import shell
    ended = targets(rows, pythons, cfg.state_dir, service, me, str(shell.program() or ""))
    if system.kind() != "windows":
        _end(ended)
        return ended
    for pid in ended:
        try:
            run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=30, creationflags=system.no_window())
        except (OSError, subprocess.SubprocessError):
            pass
    return ended
