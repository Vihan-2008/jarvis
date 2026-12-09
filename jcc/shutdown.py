"""Quit JARVIS completely, from its tray icon: the service, every background helper, the jobs and agents they started,
JARVIS's own browser windows, and last the tray helper itself.

Only this copy of JARVIS is ended: its Python programs (`-m jcc...` run by this copy's own Python), whatever owns its
port, and the browser windows that use a profile inside its own data folder. Another JARVIS on the same computer (a
development copy) is left alone. Coding jobs that are stopped this way carry on by themselves at the next start
(jcc/resilience.py).
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from jcc import system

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
    """Every process on this computer: pid, ppid, name, exe and command line (Windows)."""
    run = run or subprocess.run
    script = ("Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,ExecutablePath,CommandLine | "
              "ConvertTo-Json -Compress")
    try:
        done = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True,
                   timeout=60, creationflags=system.no_window())
        rows = json.loads(done.stdout or "[]")
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    rows = rows if isinstance(rows, list) else [rows]
    return [{"pid": int(r.get("ProcessId") or 0), "ppid": int(r.get("ParentProcessId") or 0), "name": str(r.get("Name") or ""),
             "exe": str(r.get("ExecutablePath") or ""), "cmd": str(r.get("CommandLine") or "")} for r in rows if isinstance(r, dict)]


def port_owner(port: int = PORT, run=None) -> int:
    run = run or subprocess.run
    script = f"(Get-NetTCPConnection -LocalPort {int(port)} -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1).OwningProcess"
    try:
        done = run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True,
                   timeout=30, creationflags=system.no_window())
        return int((done.stdout or "0").strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def _same(a: str, b: str) -> bool:
    return bool(a) and bool(b) and os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def targets(rows: list[dict], pythons: list[str], state_dir: Path, service: int, me: int) -> list[int]:
    """The processes to end, the service first: this copy's `-m jcc` programs, the port's owner, JARVIS's browser
    windows, and everything any of them started. Never `me` nor what `me` started (the tray quitting may itself have been
    started by the service: ending the service alone, not its whole tree, leaves the tray running to finish)."""
    by_pid = {r["pid"]: r for r in rows}
    folder = os.path.normcase(str(state_dir))
    roots = []
    if service and service in by_pid:
        roots.append(service)
    for r in rows:
        ours = (" -m jcc" in r["cmd"] and any(_same(r["exe"], p) for p in pythons)) \
            or (r["name"].lower() == "msedge.exe" and folder in os.path.normcase(r["cmd"]))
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


def quit_all(cfg, me: int | None = None, run=None, listing=None, owner=None) -> list[int]:
    """End this copy of JARVIS (Windows). Returns the pids that were ended. The caller (the tray) ends itself after."""
    if system.kind() != "windows":
        return []
    run = run or subprocess.run
    me = os.getpid() if me is None else me
    quiet = Path(system.background_python())
    pythons = [str(quiet), str(quiet.with_name("python.exe")), str(quiet.with_name("pythonw.exe"))]
    rows = (listing or processes)(run)
    service = (owner or port_owner)(PORT, run)
    ended = targets(rows, pythons, cfg.state_dir, service, me)
    for pid in ended:
        try:
            run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=30, creationflags=system.no_window())
        except (OSError, subprocess.SubprocessError):
            pass
    return ended
