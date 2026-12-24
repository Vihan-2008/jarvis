"""The last fence between the tests and the person whose computer they run on.

Each test has folders of its own and pretend keys. Should one forget, or clear up after itself once its own settings are
gone (as one did, and deleted a real saved key), what is here refuses it, whatever the environment says by then:

- the system's key store is never written to and nothing in it is deleted;
- the registry is never changed;
- JARVIS's real folders, the notes, the AI apps' sign-ins and settings, and the start-up folder are never written to.

It holds for the Python the tests run in. A program a test starts is told by the environment it is given (tests/__init__.py).
What was refused is listed at the end of the run, since the code under test may have taken the refusal in its stride, and
scripts/test_part.py then fails the run.
"""
import atexit
import json
import os
import subprocess
import sys
import traceback
from pathlib import Path

REFUSED: list[str] = []
READ: dict[str, str] = {}            # real files a test looked into, and which test: told at the end, not refused


class RealData(PermissionError):
    """A test was about to change something that belongs to the person at this computer."""


def refuse(what: str):
    REFUSED.append(what + "\n" + "".join(traceback.format_stack(limit=9)[:-2]))
    raise RealData("Refused, this is a test: " + what)


def _places() -> list[str]:
    from jcc import autostart, config
    home, data = Path.home(), config.data_home()
    roaming = Path(os.environ.get("APPDATA") or home / "AppData" / "Roaming")
    places = [data / "JarvisCommand", config.own_vault(data / "JarvisCommand"), config.OLD_VAULT.expanduser(), data / "Programs" / "JARVIS",
              home / "Applications" / "JARVIS", home / ".claude", home / ".claude.json", home / ".codex", home / ".grok", home / ".gemini",
              home / ".composio", roaming / "Claude", roaming / "obsidian", home / "Library" / "Application Support" / "Claude",
              home / "Library" / "Application Support" / "obsidian", home / ".config" / "obsidian", home / "Library" / "LaunchAgents",
              home / "Pictures" / "JARVIS", home / "Downloads" / "JARVIS", autostart.startup_folder()]
    for name in ("CODEX_HOME", "GROK_HOME"):
        if os.environ.get(name):
            places.append(Path(os.environ[name]))
    for listed in (roaming, home / "Library" / "Application Support", home / ".config"):          # where the person's own vaults are
        try:
            vaults = json.loads((listed / "obsidian" / "obsidian.json").read_text("utf-8")).get("vaults", {})
            places += [Path(v["path"]) for v in vaults.values() if isinstance(v, dict) and v.get("path")]
        except (OSError, ValueError, AttributeError):
            pass
    return [os.path.normcase(os.path.abspath(p)) for p in places]


def _is_real(path) -> bool:
    if isinstance(path, bytes):
        path = os.fsdecode(path)
    if not isinstance(path, (str, os.PathLike)):
        return False
    text = os.path.normcase(os.path.abspath(os.fspath(path)))
    return any(text == place or text.startswith(place + os.sep) for place in PLACES)


WRITES = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
CHANGES = {"os.remove": 1, "os.rename": 2, "os.mkdir": 1, "os.rmdir": 1, "os.truncate": 1, "os.link": 2, "os.symlink": 2, "shutil.rmtree": 1,
           "sqlite3.connect": 1}
REGISTRY = ("winreg.CreateKey", "winreg.SetValue", "winreg.DeleteKey", "winreg.DeleteValue")


def _watch(event: str, args) -> None:
    if event == "open":
        if _is_real(args[0]):
            if args[2] and args[2] & WRITES:
                refuse(f"writing {args[0]}")
            if str(args[0]) not in READ:
                READ[str(args[0])] = next((f"{Path(f.filename).name}:{f.lineno}" for f in reversed(traceback.extract_stack()) if Path(f.filename).name.startswith("test_")), "?")
    elif event in CHANGES:
        for path in args[:CHANGES[event]]:
            if _is_real(path):
                refuse(f"{event} {path}")
    elif event in REGISTRY:
        refuse(f"{event} {args[1] if len(args) > 1 else ''}")


class _ReadOnly:
    """Windows's key store, without the two calls that change it."""

    def __init__(self, real):
        self._real = real

    def __getattr__(self, name):
        if name in ("CredReadW", "CredFree"):
            return getattr(self._real, name)
        return lambda *args, **kwargs: refuse(f"{name} in Credential Manager")


def _guard_keys() -> None:
    from jcc import secrets
    advapi, run = secrets._advapi, subprocess.run
    secrets._advapi = lambda: (lambda real: real and _ReadOnly(real))(advapi())

    def only_a_stand_in(name):
        real = getattr(secrets, name)

        def guarded(*args, **kwargs):          # (the tests of this code bring a stand-in for the program that keeps the keys)
            if len(args) < {"_keychain_store": 3, "_secret_store": 3}.get(name, 2) and not kwargs.get("run") and subprocess.run is run:
                refuse(f"{name} {args[0] if args else ''}")
            return real(*args, **kwargs)
        setattr(secrets, name, guarded)
    for name in ("_keychain_store", "_keychain_delete", "_secret_store", "_secret_delete"):
        only_a_stand_in(name)


def _say() -> None:
    if READ:
        print(f"\nREAD: the tests looked into {len(READ)} real file(s) on this computer: " + "; ".join(f"{path} ({by})" for path, by in list(READ.items())[:20]), file=sys.stderr)
    if REFUSED:
        print(f"\nREFUSED: the tests tried {len(REFUSED)} time(s) to change real data on this computer (tests/realdata.py):", file=sys.stderr)
        for row in REFUSED[:20]:
            print(row, file=sys.stderr)


PLACES = _places()
_guard_keys()
sys.addaudithook(_watch)
atexit.register(_say)
