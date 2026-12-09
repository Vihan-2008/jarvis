"""Whether JARVIS starts at Windows sign-in. Off unless its owner turns it on (from the tray icon's menu).

It is one shortcut in the Startup folder, "JARVIS (background).lnk", that starts JARVIS in the background. The shortcut
itself is the setting: the installer and updates keep it only when it is there (jcc/update_helper.py), and the
uninstaller removes it because it is listed in the install folder's .shortcuts file.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from jcc import system
from jcc.config import ROOT

NAME = "JARVIS (background).lnk"


def startup_folder() -> Path:
    return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def link(folder: Path | None = None) -> Path:
    return (folder or startup_folder()) / NAME


def enabled(folder: Path | None = None) -> bool:
    return system.kind() == "windows" and link(folder).is_file()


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


def set_enabled(on: bool, folder: Path | None = None, root: Path = ROOT, run=None) -> bool:
    """Turn starting at sign-in on or off. Returns whether it is on afterwards."""
    if system.kind() != "windows":
        return False
    path = link(folder)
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
