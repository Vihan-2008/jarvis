"""The tools for building software, fetched by JARVIS itself so that nobody has to install them first.

Git keeps every change apart until it has been checked (jcc/projects.py), Python runs the checks, and Node.js runs and
tests many web projects. A new Windows PC has none of them, and a new Mac has only stand-ins that ask for Apple's
developer tools. The computer's own are always used when they are there. Otherwise JARVIS fetches Git the first time it is
needed and Node.js when a project first needs it: official builds, at fixed versions, kept only if the size and SHA-256
are the known ones. They stay in JARVIS's data folder ("tools"), only JARVIS and the AIs it starts see them, and nothing on the computer is changed.
Python is the one JARVIS runs on.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import zipfile
from pathlib import Path

from jcc import fetching, system

GIT_WIN = "https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/"                 # (GPL 2, by Git for Windows)
GIT_MAC = "https://github.com/desktop/dugite-native/releases/download/v2.56.1-1/"                       # (GPL 2, the build GitHub Desktop uses)
NODE = "https://nodejs.org/dist/v26.15.1/"                                                             # (MIT, by the Node.js project)
# tool -> computer -> (address, name, size in bytes, SHA-256, the folder with its programs once unpacked)
FILES = {
    "git": {
        "windows": (GIT_WIN, "MinGit-2.56.1.2-64-bit.zip", 52686313, "e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28", "cmd"),
        "mac-arm": (GIT_MAC, "dugite-native-v2.56.1-43cd244-macOS-arm64.tar.gz", 63505301, "50d3cc0c2370304a137f52083912607b458fd05b2e1fed323379a8d264b5582a", "bin"),
        "mac-intel": (GIT_MAC, "dugite-native-v2.56.1-43cd244-macOS-x64.tar.gz", 67474483, "4522e2bdcc52c8f205f5fe561d337a24fa0a16d190ac47eb85fcc09a5fdb9da4", "bin")},
    "node": {
        "windows": (NODE, "node-v26.15.1-win-x64.zip", 41382715, "d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e", "node-v26.15.1-win-x64"),
        "mac-arm": (NODE, "node-v26.15.1-darwin-arm64.tar.gz", 58495756, "61736b6519adcc3142aba5a7cffe0763cd750f96b58a27ea4c95f109d9fe6515", "node-v26.15.1-darwin-arm64/bin"),
        "mac-intel": (NODE, "node-v26.15.1-darwin-x64.tar.gz", 60010689, "e03baed9ebdf74d98987bff133984d3546458ace517fe6669c6e995ff0c61a32", "node-v26.15.1-darwin-x64/bin")},
}
LOCK = Path(__file__).with_name("scanner.lock")           # (made by scripts/lock_scanner.py)
NAMES = {"git": "Git", "node": "Node.js"}
WHERE = {"git": "https://git-scm.com/downloads", "node": "https://nodejs.org"}
# Work that is likely to need Node.js, from what was asked for.
NODE_WORK = re.compile(r"\b(node(\.?js)?|npm|npx|pnpm|yarn|react|next\.?js|vue|svelte|angular|astro|vite|express|electron|typescript|tailwind|three\.?js)\b", re.I)

_lock = threading.RLock()
_own: dict[str, bool] = {}              # tool: the computer has its own that works


class ToolMissing(ValueError):
    """A tool that is needed is not here and could not be fetched, in words for the owner."""


def machine() -> str:
    chip = platform.machine().lower()
    if system.kind() == "windows":
        return "windows" if chip in ("amd64", "x86_64", "arm64") else ""        # (Windows on ARM runs these too)
    if system.kind() == "mac":
        return "mac-arm" if chip == "arm64" else "mac-intel"
    return ""


def folder() -> Path:
    from jcc.config import load
    return load().state_dir / "tools"


def _place(tool: str) -> Path | None:
    """The folder its programs are in once it has been fetched (whether or not it has been)."""
    row = FILES[tool].get(machine())
    return folder() / tool / row[3][:12] / row[4] if row else None


def fetched(tool: str) -> bool:
    place = _place(tool)
    return bool(place) and (place / (tool + (".exe" if os.name == "nt" else ""))).is_file()


def _works(command: str) -> bool:
    """Is this program really there? Windows and macOS both have stand-ins that only offer to install it: Windows' python
    opens the Store, and a Mac's git and python3 open a window about Apple's developer tools."""
    tools = str(folder())
    path = os.pathsep.join(p for p in os.environ.get("PATH", "").split(os.pathsep) if p and not p.startswith(tools))
    found = shutil.which(command, path=path)
    if not found:
        return False
    quiet = {"stdin": subprocess.DEVNULL, "capture_output": True, "timeout": 20, "creationflags": system.no_window()}
    try:
        if system.kind() == "mac" and os.path.dirname(found) == "/usr/bin":
            return subprocess.run(["/usr/bin/xcode-select", "-p"], **quiet).returncode == 0
        if os.name == "nt" and "windowsapps" in found.lower():
            return subprocess.run([found, "--version"], **quiet).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def own(tool: str) -> bool:
    """The computer's own, looked for once (a program installed later is found: only "yes" is remembered)."""
    if not _own.get(tool):
        _own[tool] = _works(tool)
    return _own[tool]


def _first(place: Path) -> None:
    """Put a folder at the front of what this program, and every AI and check it starts, looks through."""
    rest = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p and p != str(place)]
    os.environ["PATH"] = os.pathsep.join([str(place), *rest])


def use() -> None:
    """Make what JARVIS has fetched, and its own Python, available to what it starts. Fetches nothing."""
    with _lock:
        if machine() and not own("python" if os.name == "nt" else "python3"):
            _first(Path(sys.executable).parent)
            os.environ["PIP_REQUIRE_VIRTUALENV"] = "1"         # (a project's packages go into the project, never into JARVIS)
        for tool in FILES:
            if fetched(tool) and not own(tool):
                _first(_place(tool))
                if tool == "git" and system.kind() == "mac":   # (this build is told where its own parts are)
                    top = _place(tool).parent
                    os.environ.update(GIT_EXEC_PATH=str(top / "libexec/git-core"), GIT_TEMPLATE_DIR=str(top / "share/git-core/templates"),
                                      GIT_CONFIG_SYSTEM=str(top / "etc/gitconfig"))


def unpack(archive: Path, into: Path) -> None:
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as pack:
            pack.extractall(into)
    else:
        with tarfile.open(archive) as pack:
            pack.extractall(into, filter="data")


def need(tool: str, get=fetching.get) -> None:
    """Make sure `tool` can be used, and wait for it if it has to be fetched. Raises ToolMissing."""
    if own(tool) or fetched(tool) and shutil.which(tool) == str(_place(tool) / (tool + (".exe" if os.name == "nt" else ""))):
        return
    with _lock:
        if not fetched(tool):
            row = FILES[tool].get(machine())
            if not row:
                raise ToolMissing(f"{NAMES[tool]} is needed for this. Install it from {WHERE[tool]}, then try again.")
            address, name, size, digest, _ = row
            home = folder() / tool
            home.mkdir(parents=True, exist_ok=True)
            work = Path(tempfile.mkdtemp(prefix=".new-", dir=home))        # (two programs may fetch at once: each its own, the first one is kept)
            try:
                unpack(get(address + name, size, digest, work / name), work / "all")
                final = home / digest[:12]
                try:
                    (work / "all").rename(final)
                except OSError:
                    if not fetched(tool):
                        raise
                for old in home.iterdir():                                 # (an earlier version is not kept)
                    if old != final and not old.name.startswith(".new-"):
                        shutil.rmtree(old, ignore_errors=True)
            except (OSError, ValueError, zipfile.BadZipFile, tarfile.TarError) as problem:
                why = str(problem) if isinstance(problem, fetching.NotFetched) else "It could not be unpacked."
                raise ToolMissing(f"This needs {NAMES[tool]}, and JARVIS could not fetch it. {why}") from None
            finally:
                shutil.rmtree(work, ignore_errors=True)
        use()


def scanner_can() -> bool:
    """Can JARVIS put SkillSpector on this computer by itself? Its parts are pinned for the Python that JARVIS comes with."""
    return bool(machine()) and sys.version_info[:2] == (3, 12) and importlib.util.find_spec("pip") is not None


def _python() -> str:
    exe = Path(sys.executable)
    return str(exe.with_name("python.exe") if exe.name.lower() == "pythonw.exe" else exe)


def scanner(fetch: bool = True, run=subprocess.run) -> list[str] | None:
    """The command that starts SkillSpector (NVIDIA's scanner for AI skills, Apache 2.0): the computer's own when it is
    there, else JARVIS's, put in the tools folder the first time a skill is to be scanned. None when it is not here.

    It and everything it needs come from PyPI, and pip refuses any part whose SHA-256 is not in jcc/scanner.lock."""
    found = shutil.which("skillspector")
    if found:
        return [found]
    if not scanner_can():
        return None
    home = folder() / "scanner"
    final = home / hashlib.sha256(LOCK.read_bytes()).hexdigest()[:12]
    command = [_python(), "-I", "-c", f"import sys; sys.path.insert(0, {str(final)!r}); from skillspector.cli import app; app()"]
    if final.is_dir():
        return command
    if not fetch or fetching.off() and run is subprocess.run:
        return None
    with _lock:
        if final.is_dir():
            return command
        home.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix=".new-", dir=home))
        try:
            fetching.room(home, 700_000_000)
            done = run([_python(), "-I", "-m", "pip", "install", "--isolated", "--no-input", "--disable-pip-version-check", "--no-cache-dir", "--no-deps",
                        "--only-binary", ":all:", "--require-hashes", "--no-compile", "--quiet", "--target", str(work / "all"), "-r", str(LOCK)],
                       capture_output=True, text=True, timeout=1200, stdin=subprocess.DEVNULL, creationflags=system.no_window(),
                       env={k: v for k, v in os.environ.items() if not k.startswith("PIP_")})
            if done.returncode or not (work / "all" / "skillspector").is_dir():
                raise ToolMissing("The scanner that checks skills could not be fetched. Check the internet connection, then try again.")
            (work / "all").rename(final)
            for old in home.iterdir():
                if old != final and not old.name.startswith(".new-"):
                    shutil.rmtree(old, ignore_errors=True)
        except (OSError, subprocess.SubprocessError) as problem:
            if not final.is_dir():
                raise ToolMissing(str(problem) if isinstance(problem, fetching.NotFetched) else "The scanner that checks skills could not be put on this computer.") from None
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return command


def ahead() -> None:
    """Git, before it is asked for: in the background, once an AI that builds software is connected."""
    def run():
        try:
            need("git")
        except ToolMissing:
            pass                                                           # (asked for again, and said, when it is needed)
    if machine():
        threading.Thread(target=run, daemon=True, name="toolbox").start()


def for_project(root: Path, task: str = "", say=lambda words: None) -> None:
    """Node.js, when this project uses it or the work asked for likely will. A failed fetch is not raised here: the work may
    do without it, and what cannot (the project's checks) asks again and says so."""
    if (Path(root) / "package.json").is_file() or NODE_WORK.search(task):
        try:
            if not (own("node") or fetched("node")):
                say("Getting Node.js for this work")
            need("node")
        except ToolMissing:
            pass
