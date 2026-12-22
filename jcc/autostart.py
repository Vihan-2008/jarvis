"""Whether JARVIS starts when its owner signs in. Off unless they turn it on (from the menu of its icon).

Windows: one shortcut in the Startup folder, "JARVIS (background).lnk", that starts JARVIS in the background. A Mac: one
LaunchAgent, local.jarvis.background.plist, that opens JARVIS.app in the background. That file itself is the setting: the
installer and updates keep it only when it is there (jcc/update_helper.py), and the uninstaller removes it because the
install folder's .shortcuts (on a Mac .login-agent) names it.
"""
from __future__ import annotations

import os
import plistlib
import subprocess
from pathlib import Path

from jcc import system
from jcc.config import ROOT

NAME = "JARVIS (background).lnk"
AGENT = "local.jarvis.background"


def startup_folder() -> Path:
    if system.kind() == "mac":
        return Path.home() / "Library" / "LaunchAgents"
    return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def link(folder: Path | None = None) -> Path:
    return (folder or startup_folder()) / (AGENT + ".plist" if system.kind() == "mac" else NAME)


def enabled(folder: Path | None = None) -> bool:
    return system.kind() != "linux" and link(folder).is_file()


def _listed(root: Path, path: Path, add: bool) -> None:
    """Keep the install folder's .shortcuts list (what the uninstaller removes) in step."""
    listed = root / ".shortcuts"
    try:
        lines = [line for line in listed.read_text("utf-8", errors="replace").splitlines() if line.strip()] if listed.exists() else []
    except OSError:
        return
    lines = [line for line in lines if os.path.normcase(line.strip()) != os.path.normcase(str(path))]
    if add:
        lines.append(str(path))
    if listed.exists() or add:
        try:
            listed.write_text("\n".join(lines) + ("\n" if lines else ""), "utf-8")
        except OSError:
            pass


def _agent(on: bool, path: Path, root: Path) -> bool:
    """A Mac. Through JARVIS.app when it has one, so what macOS allows JARVIS is the same either way. It takes effect at
    the next login (as installer/mac/install.sh writes it)."""
    try:
        bundle = (root / ".app-bundle").read_text("utf-8").strip()
    except OSError:
        bundle = ""
    argv = ["/usr/bin/open", "-g", "-j", "-a", bundle, "--args", "--background"] if bundle else [system.background_python(), "-m", "jcc.desktop", "--background"]
    try:
        if on:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(plistlib.dumps({"Label": AGENT, "ProgramArguments": argv, "WorkingDirectory": str(root),
                                             "RunAtLoad": True, "KeepAlive": False, "ProcessType": "Interactive"}))
            (root / ".login-agent").write_text(f"{path}\n", "utf-8")
        else:
            path.unlink(missing_ok=True)
            (root / ".login-agent").unlink(missing_ok=True)
    except OSError:
        pass
    return path.is_file()


def set_enabled(on: bool, folder: Path | None = None, root: Path = ROOT, run=None) -> bool:
    """Turn starting at sign-in on or off. Returns whether it is on afterwards."""
    if system.kind() == "linux":
        return False
    path = link(folder)
    if system.kind() == "mac":
        return _agent(on, path, root)
    if on:
        run = run or subprocess.run
        pythonw = Path(system.background_python())
        icon = root / "jarvis.ico"
        script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:JCC_LINK); $s.TargetPath = $env:JCC_PY; "
                  "$s.Arguments = '-m jcc.desktop --background'; $s.WorkingDirectory = $env:JCC_ROOT; "
                  "if (Test-Path -LiteralPath $env:JCC_ICON) { $s.IconLocation = $env:JCC_ICON }; $s.Save()")
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, timeout=60,
                creationflags=system.no_window(),
                env={**os.environ, "JCC_LINK": str(path), "JCC_PY": str(pythonw), "JCC_ROOT": str(root), "JCC_ICON": str(icon)})
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass
    now = path.is_file()
    _listed(root, path, now)
    return now
