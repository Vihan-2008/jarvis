"""Walks through the app on an Android emulator and takes a picture of each screen: python look.py <folder> <phone|tablet>
Used by the phone workflow. It stops with an error when something it should find is not on the screen."""
import re
import subprocess
import sys
import time
from pathlib import Path

HERE, APP = Path(__file__).resolve().parent, "app.jarvis.phone"
out, kind = Path(sys.argv[1]), sys.argv[2]
out.mkdir(parents=True, exist_ok=True)
SIZES = {"phone": ("1080x2400", 420), "tablet": ("1600x2560", 320)}


def adb(*args, **more):
    return subprocess.run(["adb", *args], check=more.pop("check", True), capture_output=True, **more).stdout


def shell(line):
    return adb("shell", line).decode("utf-8", "replace")


def shot(name):
    time.sleep(1.5)
    (out / f"{kind}-{name}.png").write_bytes(adb("exec-out", "screencap", "-p"))
    print("picture", name, flush=True)


def nodes():
    for _ in range(5):
        shell("uiautomator dump /sdcard/u.xml >/dev/null 2>&1 || true")
        got = adb("exec-out", "cat", "/sdcard/u.xml", check=False).decode("utf-8", "replace")
        if "<node" in got:
            return re.findall(r"<node [^>]*>", got)
        time.sleep(1)
    raise SystemExit("The screen could not be read.")


def place(words):
    for _ in range(8):
        for n in nodes():
            if words.lower() in (re.search(r' text="([^"]*)"', n)[1] + "|" + re.search(r'content-desc="([^"]*)"', n)[1]).lower():
                x = list(map(int, re.findall(r"\d+", re.search(r'bounds="([^"]*)"', n)[1])))
                if x[2] > x[0] and x[3] > x[1]:
                    return (x[0] + x[2]) // 2, (x[1] + x[3]) // 2
        time.sleep(1)
    shot("not-found")
    raise SystemExit(f"Not on the screen: {words}")


def tap(words, hold=False):
    x, y = place(words)
    shell(f"input swipe {x} {y} {x} {y} 900" if hold else f"input tap {x} {y}")
    time.sleep(1.2)


def back():
    shell("input keyevent 4")
    time.sleep(1.2)


def start():
    shell(f"am force-stop {APP}")
    shell(f"am start -W -n {APP}/.MainActivity")
    time.sleep(8)


def turn(sideways):
    shell(f"settings put system accelerometer_rotation 0; settings put system user_rotation {int(sideways)}")
    time.sleep(4)


size, density = SIZES[kind]
shell(f"wm size {size}; wm density {density}")
adb("root", check=False)
adb("wait-for-device")
time.sleep(5)
start()
shell(f"am force-stop {APP}")
data = shell(f"find /data/data/{APP} -name jarvis.db").strip()
sql = subprocess.run([sys.executable, str(HERE / "sample.py")], check=True, capture_output=True).stdout
subprocess.run(["adb", "shell", f"sqlite3 {data}"], input=sql, check=True)
owner = shell(f"stat -c %u:%g {data}").strip()
shell(f"chown {owner} {data}*; restorecon {data}*")
start()

listed = kind == "tablet"                         # (the list of chats is always there on a tablet)
if not listed:
    shot("home")
    tap("Chats and settings")
place("Two days in the hills")
shot("list")
tap("Projects")
shot("projects")
tap("Weekend trips")
shot("project")
tap("Back")
tap("Back")
tap("Older chats")
shot("older")
tap("Back")
tap("Explain torque", hold=True)
shot("sheet")
tap("Rename")
shot("rename")
tap("Cancel")
if not listed:
    place("Two days in the hills")
tap("Two days in the hills")
shot("chat")
tap("Reply to this answer")
shot("reply")
back()
if kind == "tablet":
    tap("Show or hide the list of chats")
    shot("list-hidden")
    tap("Show or hide the list of chats")
turn(True)
shot("sideways")
turn(False)
shell("cmd uimode night yes")
time.sleep(3)
shot("dark")
shell("cmd uimode night no; settings put system font_scale 1.6")
time.sleep(4)
shot("large-words")
shell("settings put system font_scale 1.0")
if kind == "tablet":                              # (what a third of a split screen leaves)
    shell("wm size 800x2560")
    time.sleep(4)
    shot("narrow")
if not shell(f"pidof {APP}").strip():
    raise SystemExit("The app closed by itself.")
