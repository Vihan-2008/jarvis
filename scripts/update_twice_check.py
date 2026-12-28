"""JARVIS is opened again while it is installing an update: does only one updater work, does its owner see that something
is happening, and is the new version whole and open at the end?

    python scripts/update_twice_check.py --old JARVIS-windows.zip --new JARVIS-windows.zip [--shots folder] [--see]

Installs the old package as a person would, in a temporary folder, lets the new one wait there as a fetched update, and
then goes through what an owner does: opening JARVIS from its icon and, as nothing seems to happen, opening it again;
and pressing Install in its open window, and opening it again. --see only tells what happened, and never fails (it was
written to look at the versions that had this fault). It stops whatever JARVIS runs: only on GitHub's machines.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import window_check  # noqa: E402
from jcc import update_helper  # noqa: E402
from update_from_release_check import run, stop, version_in  # noqa: E402

WINDOWS = sys.platform == "win32"
MOMENTS = ((3, 8), (1, 5, 12), (0.3, 16, 19), (6, 10, 14, 18, 22))          # when JARVIS is opened again, in seconds after the first


EVERY_LAYER = """ObjC.import('CoreGraphics'); JSON.stringify(ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1 | 16, 0)))
  .filter(w => (w.kCGWindowAlpha ?? 1) > 0).map(w => [w.kCGWindowOwnerName || '', w.kCGWindowName || '', w.kCGWindowBounds.Width, w.kCGWindowBounds.Height]))"""


def windows() -> list[tuple[str, int, int]]:
    """Every window on the screen that is large enough to be seen: what it is called, and its size."""
    if not WINDOWS:
        told = subprocess.run(["osascript", "-l", "JavaScript", "-e", EVERY_LAYER], capture_output=True, text=True, timeout=30)
        rows = json.loads(told.stdout or "[]")
        # (the updater's small window is macOS's own osascript, which may not say what its window is called)
        return [("JARVIS: " + (name or "updating") if app in ("JARVIS", "osascript") else app, wide, high) for app, name, wide, high in rows]
    import ctypes
    from ctypes import wintypes
    user, found = ctypes.windll.user32, []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(handle, _):
        if user.IsWindowVisible(handle):
            text, box = ctypes.create_unicode_buffer(300), wintypes.RECT()
            user.GetWindowTextW(handle, text, 300)
            user.GetWindowRect(handle, ctypes.byref(box))
            found.append((text.value, box.right - box.left, box.bottom - box.top))
        return True
    user.EnumWindows(each, 0)
    return found


def jarvis_windows() -> list[str]:
    return [f"{name} {wide}x{high}" for name, wide, high in windows() if "JARVIS" in name and wide > 200 and high > 80]


def wrong_files(app: Path, package: Path) -> list[str]:
    """The program files that are missing or not as the package has them."""
    wrong = []
    with zipfile.ZipFile(package) as source:
        top = min((n for n in source.namelist() if ("/" + n).endswith("/VERSION")), key=lambda n: n.count("/"))[:-len("VERSION")]
        for name in source.namelist():
            inside = name[len(top):]
            if name.startswith(top) and not name.endswith("/") and (inside == "VERSION" or inside.startswith(("jcc/", "config/", "installer/"))):
                here = app / inside
                if not here.exists() or here.read_bytes() != source.read(name):
                    wrong.append(inside)
    if wrong:
        print(len(wrong), "files are not the new ones:", wrong[:12])
    return wrong


def press_install() -> None:
    page = urllib.request.urlopen("http://127.0.0.1:8765/", timeout=20)
    token = re.search(r'const TOKEN="([^"]+)"', page.read().decode("utf-8"))[1]
    ask = urllib.request.Request("http://127.0.0.1:8765/api/updates", json.dumps({"action": "install"}).encode(),
                                 {"Content-Type": "application/json", "X-JCC-Token": token, "Origin": "http://127.0.0.1:8765"})
    print("Install was pressed:", urllib.request.urlopen(ask, timeout=20).status)


class Watch:
    """What was seen, from the moment JARVIS is opened: its windows, and how many updaters work at once."""

    def __init__(self, shots: Path | None, name: str):
        self.began, self.seen, self.helpers, self.done, self.shots, self.name = time.time(), [], [], False, shots, name
        self.threads = [threading.Thread(target=what, daemon=True) for what in (self.look, self.count)]
        [thread.start() for thread in self.threads]

    def look(self):
        last, shot = None, 0
        while not self.done:
            try:
                now = jarvis_windows()
            except Exception as problem:  # noqa: BLE001
                now = [f"({type(problem).__name__})"]
            if now != last:
                self.seen.append((round(time.time() - self.began, 1), now))
                last = now
                if self.shots and now and shot < 6:
                    shot += 1
                    self.picture(f"{self.name}-{shot}")
            time.sleep(0.2)

    def picture(self, name: str) -> None:
        self.shots.mkdir(parents=True, exist_ok=True)
        target = str(self.shots / f"{name}.png")
        subprocess.Popen(["screencapture", "-x", target] if not WINDOWS else
                         ["powershell", "-NoProfile", "-Command", "Start-Sleep -Milliseconds 700; " + window_check.SHOOT.format(target)])

    def count(self):
        while not self.done:
            if WINDOWS:
                told = window_check.powershell("Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' OR Name='python.exe'\" | Where-Object { $_.CommandLine -match "
                                               "'update_helper' } | ForEach-Object { $_.ProcessId }")
                pids = told.split()
            else:
                pids = subprocess.run(["pgrep", "-f", "update_helper.py --package"], capture_output=True, text=True).stdout.split()
            if not self.helpers or self.helpers[-1][1] != pids:
                self.helpers.append((round(time.time() - self.began, 1), pids))
            time.sleep(0.3)

    def end(self):
        self.done = True
        [thread.join(20) for thread in self.threads]

    def dark(self, until: float) -> float:
        """The longest time with no window of JARVIS's to be seen, up to then."""
        rows, worst = self.seen + [(until, None)], 0.0
        for (at, now), (then, _) in zip(rows, rows[1:]):
            if not now and at < until:
                worst = max(worst, min(then, until) - at)
        return round(worst, 1)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--old", required=True)
    parser.add_argument("--new", required=True)
    parser.add_argument("--shots", default="")
    parser.add_argument("--see", action="store_true")
    parser.add_argument("--turns", default="")
    parser.add_argument("--call-new", default="", help="give the new package this version")
    args = parser.parse_args(argv)
    if os.environ.get("GITHUB_ACTIONS") != "true":
        print("This check stops the JARVIS that is running, so it only runs on GitHub's machines.")
        return 2
    tmp = Path(tempfile.mkdtemp(prefix="jarvis-twice-")).resolve()
    state = Path(os.environ["LOCALAPPDATA"], "JarvisCommand") if WINDOWS else Path.home() / "Library" / "Application Support" / "JarvisCommand"
    app, old, new = tmp / "JARVIS", Path(args.old).resolve(), Path(args.new).resolve()
    before, after, bad = version_in(old), version_in(new), 0
    print(f"{before} is installed, {after} waits", flush=True)
    setup = update_helper.unpack(old, tmp / "old")
    if args.call_new:                                             # (the same program again, only called a newer version)
        after, renamed = args.call_new, tmp / new.name
        with zipfile.ZipFile(new) as source, zipfile.ZipFile(renamed, "w", zipfile.ZIP_DEFLATED) as target:
            top = min((n for n in source.namelist() if ("/" + n).endswith("/VERSION")), key=lambda n: n.count("/"))
            for info in source.infolist():
                target.writestr(info, (after + "\n").encode() if info.filename == top else source.read(info))
        new = renamed
        print(f"called {after}", flush=True)
    if WINDOWS:
        install = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(setup), "-Quiet", "-InstallDir", str(app), "-Vault", str(tmp / "Vault"),
                   "-ShortcutDir", str(tmp / "Links"), "-NoObsidian"]
    else:
        install = ["/bin/bash", str(setup), "--quiet", "--no-obsidian", "--no-wake-word", "--no-login", "--install-dir", str(app), "--bundle-dir", str(tmp / "Apps"),
                   "--vault", str(tmp / "Vault")]
    turns = [(kind, moments) for moments in MOMENTS for kind in ("icon", "button")]
    for number, (kind, moments) in enumerate(turns):
        if args.turns and str(number) not in args.turns.split(","):
            continue
        name = f"{number}-{kind}"
        print(f"\n===== {name}: opened again after {', '.join(map(str, moments))} s", flush=True)
        for _ in range(2):                                        # (what a fault left running, too)
            try:
                stop(app, state)
            except Exception as problem:  # noqa: BLE001
                print("stopping:", type(problem).__name__)
            time.sleep(3)
        for _ in range(20):                                       # a new folder each time: nothing of the turn before counts
            shutil.rmtree(app, ignore_errors=True)
            if not app.exists():
                break
            time.sleep(1)
        assert subprocess.run(install, cwd=setup.parent, capture_output=True).returncode == 0
        for left in ("update-status.json", "update-running.json", "update-opened"):       # (or it installs the turn before's at its start)
            (state / left).unlink(missing_ok=True)
        if kind == "button":
            window_check.open_it(app)
            assert update_helper.wait_answering(120), "the old version answers"
            time.sleep(12)
        waiting = state / "updates" / after
        waiting.mkdir(parents=True, exist_ok=True)
        package = waiting / new.name
        package.write_bytes(new.read_bytes())
        sha = hashlib.sha256(new.read_bytes()).hexdigest()
        for left in ("update.log", "update-result.json", "update-failed.json"):
            (state / left).unlink(missing_ok=True)
        (state / "update-status.json").write_text(json.dumps({"checked_at": time.time(), "current": before, "latest": after, "available": True, "signed": True,
                                                              "ready": {"version": after, "path": str(package), "sha256": sha}}), "utf-8")
        watch = Watch(Path(args.shots) if args.shots else None, name)
        if kind == "icon":
            window_check.open_it(app)
        else:                                                     # what the Install button makes the service do (jcc/gui.py, update_action)
            try:
                press_install()
                python = (app / ".python").read_text("utf-8").splitlines()[0].strip()        # what the page keeps then (nova-voice.js)
                keep = f"import json, time; from jcc import config, placement; placement.set_pref(config.load(), 'nv-installing', json.dumps({{'v': '{after}', 'at': time.time() * 1000}}))"
                subprocess.run([python, "-c", keep], cwd=app, env={**os.environ, "PYTHONPATH": str(app)}, timeout=60)
            except OSError as problem:                            # (the service may be gone before it has answered)
                print("pressing Install:", problem)
        for moment in moments:
            time.sleep(max(0, watch.began + moment - time.time()))
            try:
                window_check.open_it(app)
            except OSError as problem:
                print(f"opening it at {moment} s: {problem}")
        until = time.time() + 150
        while time.time() < until:
            time.sleep(1)
            if time.time() - watch.began > moments[-1] + 25 and update_helper.answering() and not watch.helpers[-1][1] and jarvis_windows():
                break
        took = time.time() - watch.began
        time.sleep(4)
        watch.end()
        result = json.loads((state / "update-result.json").read_text("utf-8")) if (state / "update-result.json").exists() else {}
        text = (state / "update.log").read_text("utf-8", errors="replace") if (state / "update.log").exists() else ""
        most = max(len(pids) for _, pids in watch.helpers)
        there = update_helper.installed_version(app)
        python = (app / ".python").read_text("utf-8").splitlines()[0].strip()
        sign = subprocess.run([python, "-c", "from jcc import config, updates; print(bool(updates.status(config.load()).get('installing')), updates.last_result(config.load()).get('ok') is False)"], cwd=app,
                              env={**os.environ, "PYTHONPATH": str(app)}, capture_output=True, text=True).stdout.strip()
        checks = {"one updater at a time": most == 1 and text.count("running the installer") == 1, f"{after} is installed": there == after,
                  "it answers": update_helper.answering(), "its window is open": bool(jarvis_windows()), "the update was finished": result.get("ok") is True,
                  "the sign that it is installing is gone": sign.split()[:1] == ["False"], "it does not say that the update failed": sign.split()[1:] == ["False"], "every file is the new one": not wrong_files(app, new),
                  "never more than 4 seconds without anything to see": watch.dark(took) <= 4}
        if os.name == "nt":
            import ctypes
            title = ctypes.create_unicode_buffer(200)
            ctypes.windll.user32.GetWindowTextW(ctypes.windll.user32.GetForegroundWindow(), title, 200)
            print("in front at the end:", ascii(title.value))
        print("updaters at work:", watch.helpers, "\nwindows:", *[f"  {at:6} {now}" for at, now in watch.seen], f"\nlongest time with nothing to see: {watch.dark(took)} s", sep="\n")
        print("log:\n" + "\n".join(line[:170] for line in text.splitlines() if "     " not in line))
        for what, good in checks.items():
            bad += not good
            print(f"RESULT {name} " + ("ok      " if good else "FAILED  ") + what, flush=True)
    return 0 if args.see or not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
