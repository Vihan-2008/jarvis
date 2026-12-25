"""Does an INSTALLED JARVIS open in a window of its own?

    python scripts/window_check.py --app-dir <install folder> [--shot picture.png] [--no-open]

Opens JARVIS the way a click on its icon does (--no-open: it is open already), waits for its window, and says how large
it is, and that it can be moved with the mouse. Used on GitHub's machines after installing the real package; the
picture is for a person to look at.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
FIND = r"""
Add-Type @'
using System; using System.Text; using System.Collections.Generic; using System.Runtime.InteropServices;
public static class Look {
  delegate bool Each(IntPtr h, IntPtr p);
  [StructLayout(LayoutKind.Sequential)] public struct Box { public int l, t, r, b; }
  [DllImport("user32.dll")] static extern bool EnumWindows(Each e, IntPtr p);
  [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out Box b);
  public static List<string> All() {
    var found = new List<string>();
    EnumWindows((h, p) => { uint pid; var s = new StringBuilder(300); Box b; GetWindowThreadProcessId(h, out pid); GetWindowText(h, s, 300); GetWindowRect(h, out b);
      if (IsWindowVisible(h) && s.Length > 0) found.Add(pid + "|" + (b.r - b.l) + "|" + (b.b - b.t) + "|" + b.l + "|" + b.t + "|" + s); return true; }, IntPtr.Zero);
    return found; } }
'@
$mine = @(Get-Process JARVIS -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
[Look]::All() | Where-Object { WHICH ($mine -contains [int]$_.Split('|')[0]) }
"""
SHOOT = ("Add-Type -AssemblyName System.Windows.Forms, System.Drawing; $b = [Windows.Forms.Screen]::PrimaryScreen.Bounds; "
         "$p = New-Object Drawing.Bitmap $b.Width, $b.Height; [Drawing.Graphics]::FromImage($p).CopyFromScreen(0, 0, 0, 0, $p.Size); $p.Save('{}')")


def powershell(script: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=90).stdout


def bundle(app: Path) -> str:
    return (app / ".app-bundle").read_text("utf-8").strip()


def open_it(app: Path) -> None:
    subprocess.Popen(["/usr/bin/open", "-a", bundle(app)] if MAC else [str(app / "runtime" / "desktop" / "JARVIS.exe")], cwd=app)


def its_windows(own: bool = True) -> list[dict]:
    """The windows JARVIS's own program shows: {title, width, height}; with own=False, what every other program shows."""
    if WINDOWS:
        rows = [line.strip().split("|", 5) for line in powershell(FIND.replace("WHICH", "" if own else "-not")).splitlines() if line.count("|") >= 5]
        return [{"title": title, "width": int(width), "height": int(height), "x": int(x), "y": int(y)} for _, width, height, x, y, title in rows]
    sys.path.insert(0, str(ROOT))
    from jcc import macax
    return [{"title": row.get("name") or "", "width": row["box"][2] - row["box"][0], "height": row["box"][3] - row["box"][1],
             "x": row["box"][0], "y": row["box"][1]}
            for row in macax.mac().rows() if (row.get("app") == "JARVIS") is own]


def left_over(seconds: float = 60) -> list[str]:
    """Windows of an older JARVIS, shown by a browser, that are still there after this long."""
    until = time.time() + seconds
    while True:
        found = [row["title"] for row in its_windows(False) if (row["title"].startswith("JARVIS") or "127.0.0.1" in row["title"]) and row["width"] > 500]
        if not found or time.time() > until:
            return found
        time.sleep(2)


def pull(x: int, y: int, right: int, down: int) -> None:
    """Take hold of what is at this point of the screen with the real mouse, move it, and let go."""
    if WINDOWS:
        import ctypes
        user = ctypes.windll.user32

        def mouse(what: str, x: int, y: int) -> None:
            user.SetCursorPos(x, y)
            if what in ("press", "release"):
                user.mouse_event(2 if what == "press" else 4, 0, 0, 0, 0)
    else:
        sys.path.insert(0, str(ROOT))
        from jcc import macax
        kinds = {"move": 5, "press": 1, "drag": 6, "release": 2}

        def mouse(what: str, x: int, y: int) -> None:
            macax.mac()._mouse(kinds[what], x, y)
    mouse("move", x, y)
    time.sleep(0.4)
    mouse("press", x, y)
    try:
        for step in range(1, 21):
            time.sleep(0.04)
            mouse("drag", x + right * step // 20, y + down * step // 20)
        time.sleep(0.3)
    finally:
        mouse("release", x + right, y + down)
    time.sleep(1)


def close_questions() -> None:
    """While macOS asks whether JARVIS may use the microphone, no window of JARVIS's follows the mouse. On GitHub's
    machines nobody is there to answer, so the question is closed; on anybody's own Mac it is left alone."""
    if MAC and os.environ.get("GITHUB_ACTIONS") == "true" and subprocess.run(["killall", "UserNotificationCenter"], capture_output=True).returncode == 0:
        print("closed a question of macOS's first: a window cannot be moved while it is open")
        time.sleep(3)


def can_be_moved() -> bool:
    """Its owner moves the window by the top of the page (Windows; a Mac has Pulls). Tried a few times: on a small screen it
    opens maximised, and the first pull then only takes it out of that."""
    for turn in range(3):
        before = next((row for row in its_windows() if row["width"] > 500), None)
        if not before:
            return False
        right, down = -60, 40
        pull(before["x"] + int(before["width"] * (0.45, 0.3, 0.6)[turn]), max(before["y"], 0) + 48, right, down)       # (maximised, its edge lies outside the screen)
        after = next((row for row in its_windows() if row["width"] > 500), before)
        moved = (after["x"] - before["x"], after["y"] - before["y"])
        print(f"dragged by the top of its page by {right}, {down}: the window moved by {moved[0]}, {moved[1]}" + (f" and is now {after['width']} x {after['height']}" if after["width"] != before["width"] else ""), flush=True)
        if abs(moved[0] - right) < 25 and abs(moved[1] - down) < 25:
            return True
    return False


SETUP_BAR = ((0.45, 48), (0.3, 26), (0.6, 12), (0.68, 40), (0.52, 6))          # where the bar of the first start is empty: share of its width, points from its top
TOP_BAR = ((0.56, 48), (0.62, 26), (0.68, 12), (0.6, 40), (0.53, 6))           # and the bar of the everyday page: right of Talk and Chat, left of its buttons


MENU_BAR = 25                                  # macOS lets no window above it, however far the mouse goes on


class Pulls:
    """Does a window that has just opened follow the mouse, wherever its top bar is empty? (A Mac only.) Start it before
    JARVIS opens: it waits for a window of a JARVIS that was not there yet and pulls at once, as a person does (160 points
    within half a second), down and up again, at every spot. All of them have to follow, one after the other, twice
    around. Every pull is printed with how long after the window appeared it came, so the first seconds stay visible.
    Shorter, slower pulls are no measure: macOS holds a window's edge at the edges of the screen, any app's.

    A pull that falls short is tried at once on Apple's own Calculator, which is not there otherwise. It is the machine's
    when that falls short too, or while macOS has a question open; one more may stay unexplained, and is printed.
    Up, a window can only go as far as the menu bar: that way it is judged by the room there was, and only pulled when there
    is enough of it (a window that stays put never passes). After any short pull Calculator is pulled 20 times at the end;
    that only shows what this machine does to any window and changes nothing in the verdict."""

    def __init__(self, label: str, spots=TOP_BAR, shot: str = ""):
        sys.path.insert(0, str(ROOT))
        from jcc import macax
        self.mac, self.label, self.spots, self.shot, self.rows, self.good = macax.mac(), label, spots, shot, [], False
        self.known = {row["pid"] for row in self.mac.rows() if row["app"] == "JARVIS" and row["box"][2] - row["box"][0] > 500}
        self.thread = threading.Thread(target=self._safely, daemon=True)
        self.thread.start()

    def window(self, app: str) -> dict | None:
        return next((row for row in self.mac.rows() if row["app"] == app and row["pid"] not in self.known
                     and row["box"][2] - row["box"][0] > (500 if app == "JARVIS" else 150)), None)

    def _safely(self) -> None:
        try:
            self._measure()
        except Exception as problem:
            print(f"PULLS {self.label}: stopped, {problem!r}", flush=True)

    def _measure(self) -> None:
        until = time.time() + 900
        while not self.window("JARVIS"):
            if time.time() > until:
                print(f"PULLS {self.label}: no new window of JARVIS's came", flush=True)
                return
            time.sleep(0.1)
        self.opened, in_a_row, unexplained, turn = time.time(), 0, 0, 0
        while in_a_row < 4 * len(self.spots) and time.time() - self.opened < 240:
            share, y = self.spots[turn // 2 % len(self.spots)]
            now = self.window("JARVIS")
            row = self._pull("JARVIS", share, y, -160 if now and now["box"][1] - MENU_BAR >= 100 else 160)
            turn += 1
            if row["followed"]:
                in_a_row += 1
                continue
            in_a_row = 0
            if row["question"]:
                close_questions()
                continue
            subprocess.run(["open", "-a", "Calculator"], timeout=60)
            wait = time.time() + 30                    # (a busy machine takes its time to show it)
            while not self.window("Calculator") and time.time() < wait:
                time.sleep(0.2)
            time.sleep(1)
            compared = self.window("Calculator") is not None
            if not compared:
                print(f"PULLS {self.label}: Calculator did not open, so that pull stays unexplained", flush=True)
            other = self._pull("Calculator", 0.7, 14, 160) if compared else {"followed": True}
            subprocess.run(["osascript", "-e", 'quit app "Calculator"'], capture_output=True, timeout=60)
            subprocess.run(["osascript", "-e", 'tell application "JARVIS" to activate'], capture_output=True, timeout=60)
            time.sleep(1)
            unexplained += bool(other["followed"])
        if self.shot:
            subprocess.run(["screencapture", "-x", self.shot], timeout=30)
        self.good = in_a_row >= 4 * len(self.spots) and unexplained <= 1
        if any(not row["followed"] for row in self.rows if row["app"] == "JARVIS"):
            try:
                self._what_any_window_does()
            except Exception as problem:               # (only shown, so it decides nothing)
                print(f"PULLS {self.label}: Calculator could not be compared, {problem!r}", flush=True)

    def _what_any_window_does(self) -> None:
        subprocess.run(["open", "-a", "Calculator"], timeout=60)
        wait = time.time() + 30
        while not self.window("Calculator") and time.time() < wait:
            time.sleep(0.2)
        time.sleep(1)
        rows = [self._pull("Calculator", 0.7, 14, -160 if turn % 2 else 160) for turn in range(20)]
        off = sorted((abs(row["moved"] - row["reach"]) for row in rows), reverse=True)
        print(f"PULLS {self.label}: Calculator, 20 pulls on this machine, was off by {', '.join(map(str, off))}", flush=True)
        subprocess.run(["osascript", "-e", 'quit app "Calculator"'], capture_output=True, timeout=60)
        subprocess.run(["osascript", "-e", 'tell application "JARVIS" to activate'], capture_output=True, timeout=60)
        time.sleep(1)

    def _pull(self, app: str, share: float, y: int, down: int) -> dict:
        row = self.window(app)
        if not row:
            raise RuntimeError(f"{app} shows no window now")
        left, top, right, _ = row["box"]
        x, y = left + int((right - left) * share), top + y
        question = subprocess.run(["pgrep", "-x", "UserNotificationCenter"], capture_output=True).returncode == 0
        front = self.mac.front_pid() == row["pid"]
        self.mac._mouse(5, x, y)
        time.sleep(0.15)
        pressed = time.time()
        self.mac._mouse(1, x, y)
        try:
            for step in range(1, 21):
                time.sleep(max(0.0, pressed + step * 0.025 - time.time()))
                self.mac._mouse(6, x, y + down * step // 20)
            time.sleep(0.3)
        finally:
            self.mac._mouse(2, x, y + down)
        time.sleep(0.5)
        now = self.window(app)
        moved = now["box"][1] - top if now else 0
        reach = max(down, min(0, MENU_BAR - top)) if down < 0 else down
        self.rows.append({"app": app, "after": round(pressed - self.opened, 1), "at": [share, y - top], "top": top, "wanted": down, "reach": reach, "moved": moved, "followed": abs(moved - reach) <= 25,
                          "front": front, "question": question, "load": round(os.getloadavg()[0], 1)})
        print(f"PULLS {self.label}: {json.dumps(self.rows[-1])}", flush=True)
        return self.rows[-1]

    def finish(self) -> bool:
        self.thread.join(1200)
        mine = [row for row in self.rows if row["app"] == "JARVIS"]
        short = [f"{row['moved']} of {row['reach']} after {row['after']} s" for row in mine if not row["followed"]]
        print(f"PULLS {self.label}: JARVIS followed {len(mine) - len(short)} of {len(mine)} pulls" + (f"; fell short: {', '.join(short)}" if short else "") + f". {'ok' if self.good else 'FAILED'}", flush=True)
        return self.good


def everyday_page(app: Path) -> None:
    """From the next start on JARVIS shows its everyday page, as if its owner had finished the first-start guide (a test's JARVIS)."""
    python = (app / ".python").read_text("utf-8").strip()
    subprocess.run([python, "-c", "from jcc import config, placement; placement.set_pref(config.load(), 'nv-welcomed', '1')"], cwd=app, check=True, timeout=120)


def quit_it(app: Path) -> bool:
    """Quit JARVIS as its menu does (a Mac only). Whether its windows are gone."""
    subprocess.run(["osascript", "-e", f'tell application "{bundle(app)}" to quit'], capture_output=True, timeout=60)
    until = time.time() + 30
    while its_windows() and time.time() < until:
        time.sleep(0.5)
    time.sleep(1)            # (opened within a quarter of a second of quitting, macOS now and then still counts it as open and opens nothing: no person is that quick)
    return not its_windows()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--app-dir", required=True)
    parser.add_argument("--shot", default="")
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args(argv)
    app = Path(args.app_dir).resolve()
    beside = (lambda name: str(Path(args.shot).with_name(name))) if args.shot else (lambda name: "")
    pulls = Pulls("fresh start", SETUP_BAR, beside("mac-pulled-fresh.png")) if MAC and not args.no_open else None
    if not args.no_open:
        open_it(app)
    found, until = [], time.time() + 90
    while not found and time.time() < until:
        time.sleep(1)
        found = [row for row in its_windows() if row["width"] > 500 and row["height"] > 350]
    if found:
        time.sleep(6)                                    # (its page: the picture should show JARVIS, not an empty window)
        if args.no_open:
            left_over(40)                                # (after an update: the older one's window closes itself first)
    if args.shot:
        Path(args.shot).parent.mkdir(parents=True, exist_ok=True)
        if MAC:
            subprocess.run(["screencapture", "-x", args.shot], timeout=30)
        else:
            powershell(SHOOT.format(args.shot))
    if not found:
        print("JARVIS's own window did not open. What its program shows:", json.dumps(its_windows()))
        return 1
    print(f"JARVIS opened in a window of its own: {found[0]['width']} x {found[0]['height']}" + (f", \"{found[0]['title']}\"" if found[0]["title"] else ""))
    if MAC and args.no_open:
        return 0                                         # (whoever opened it pulls at it)
    if not (pulls.finish() if MAC else can_be_moved()):
        print("JARVIS's window could not be moved by dragging the top of it.")
        return 1
    if MAC:                                              # and the page its owner sees every day after that
        everyday_page(app)
        if not quit_it(app):
            print("JARVIS's window was still there after Quit.")
            return 1
        again = Pulls("quit and reopened, everyday page", TOP_BAR, beside("mac-pulled-everyday.png"))
        open_it(app)
        if not again.finish():
            print("JARVIS's window, opened again, could not be moved by dragging the top of it.")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
