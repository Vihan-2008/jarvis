"""Trial only. JARVIS's real window, the test editor and hold.py on a desktop nobody sees. It never touches a window of a program it did not start.
python bench.py <test install> <port> <editor.exe> <scenario> ..."""
import ctypes, json, os, subprocess, sys, time
from ctypes import wintypes as w
from pathlib import Path
import hold
from hold import u, k, P, look, rect, pid, place
base, port, editor = Path(sys.argv[1]).resolve(), int(sys.argv[2]), Path(sys.argv[3]).resolve(); assert 18700 < port < 18899
S = base.parent.parent; env = {a: b for a, b in os.environ.items() if not a.startswith(("JCC_", "ELECTRON", "ANTHROPIC", "CLAUDE"))}; home = base/"home"
env.update(LOCALAPPDATA=str(home), APPDATA=str(home), USERPROFILE=str(home), HOME=str(home), JCC_NO_CREDMAN="1")
class SI(ctypes.Structure): _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desk", w.LPWSTR), ("title", w.LPWSTR), ("a", w.DWORD*8), ("sw", w.WORD), ("r2", w.WORD), ("b", P), ("h", w.HANDLE*3)]
class PI(ctypes.Structure): _fields_ = [("p", w.HANDLE), ("t", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]
u.SetProcessDpiAwarenessContext(P(-4)); u.CreateDesktopW.restype = P; name = f"ap{os.getpid()}"; desk = u.CreateDesktopW(name, None, None, 0, 0x10000000, None); assert desk and u.SetThreadDesktop(desk)
mine = {}
def run(*command, folder=None):
    s, p = SI(), PI(); s.cb = ctypes.sizeof(s); s.desk = "winsta0\\" + name; cmd = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(c) for c in command]))
    block = ctypes.create_unicode_buffer("".join(f"{a}={b}\0" for a, b in sorted(env.items())) + "\0")
    assert k.CreateProcessW(None, cmd, None, None, False, 0x08000400, block, str(folder or base), ctypes.byref(s), ctypes.byref(p)), ctypes.get_last_error()
    mine[p.pid] = p; return p
def alive(p): c = w.DWORD(); k.GetExitCodeProcess(w.HANDLE(p.p), ctypes.byref(c)); return c.value == 259
def end(p, tree=False): return subprocess.run(["taskkill", *(["/T"] if tree else []), "/F", "/PID", str(p.pid)], capture_output=True, text=True).returncode
kind = ctypes.WINFUNCTYPE(w.BOOL, P, P); u.EnumDesktopWindows.argtypes = [P, kind, P]; u.EnumChildWindows.argtypes = [P, kind, P]
def cls(h): b = ctypes.create_unicode_buffer(200); u.GetClassNameW(P(h), b, 200); return b.value
def title(h): b = ctypes.create_unicode_buffer(400); u.InternalGetWindowText(P(h), b, 400); return b.value
def tops(seen=True): out = []; u.EnumDesktopWindows(desk, kind(lambda h, _: out.append(h) or True if not seen or u.IsWindowVisible(h) else True), None); return out
def kids(h): out = []; u.EnumChildWindows(h, kind(lambda c, _: out.append(c) or True), None); return out
def wait(test, most=10.0, step=.05):
    t = time.time()
    while time.time() - t < most:
        got = test()
        if got: return got
        time.sleep(step)
def send(h, m, a=0, b=0, most=1500):
    out = ctypes.c_size_t(); u.SendMessageTimeoutW.argtypes = [P, w.UINT, P, P, w.UINT, w.UINT, P]; return (u.SendMessageTimeoutW(h, m, a, b, 2, most, ctypes.byref(out)), out.value)
def words(h):
    edit = next((c for c in kids(h) if "EDIT" in cls(c).upper()), None)
    if not edit: return None
    b = ctypes.create_unicode_buffer(4000); send(edit, 0x000D, 4000, ctypes.cast(b, P)); return b.value
def type_in(h, text):
    edit = next(c for c in kids(h) if "EDIT" in cls(c).upper())
    for c in text: u.PostMessageW(edit, 0x0102, ord(c), 0)
def on_screen(r):
    u.MonitorFromRect.restype = P; q = w.RECT(*r); return bool(u.MonitorFromRect(ctypes.byref(q), 0))

class Jarvis:
    def __init__(self, *more):
        log = base/f"serve{time.time():.0f}.log"
        self.service = run(sys.executable, "-c", f"import sys,runpy;sys.stdout=sys.stderr=open(r'{log}','w',encoding='utf-8',buffering=1);sys.argv=['serve_win.py','{port}',r'{base/'app'}',r'{base}'];runpy.run_path(r'{S/os.environ.get('TRIAL_SERVICE', 'serve_win.py')}',run_name='__main__')")
        assert wait(lambda: log.exists() and "ready" in log.read_text("utf-8"), 40), "the service did not start"
        before = set(tops()); self.p = run(base/"rt"/"JARVIS.exe", f"--jarvis-state={base/'state'}", f"--jarvis-port={port}", f"--remote-debugging-port={port+100}", f"--trial-port={port+200}", "--mute-audio", *more)
        self.h = wait(lambda: next((h for h in tops() if h not in before and pid(h) == self.p.pid and cls(h) == "Chrome_WidgetWin_1" and "Workspace" in title(h)), None), 40); assert self.h, "JARVIS's window did not come"; time.sleep(1.5)
    def end(self):
        for p in (self.p, self.service):
            if alive(p): end(p, True)
        wait(lambda: not alive(self.p) and not alive(self.service)); time.sleep(1.5)
    def move(self, x, y, a, b): u.SetWindowPos(self.h, None, x, y, a, b, 0x14)

count = 0
class App:
    """The test editor. Its window is the one that was not there before, and is its own process's."""
    def __init__(self, *flags, big=False):
        global count; count += 1; self.name = f"Editor {os.getpid()} {count}"; self.log = base/f"editor{os.getpid()}-{count}.log"; self.log.write_text(""); before = set(tops())
        self.p = run(editor, self.name, self.log, "".join(flags) or "-"); self.h = wait(lambda: next((h for h in tops() if h not in before and pid(h) == self.p.pid), None)); assert self.h; time.sleep(.4)
        if big: u.ShowWindowAsync(self.h, 3); wait(lambda: u.IsZoomed(self.h)); time.sleep(.3)
        self.was = look(self.h)
    def state(self):
        if not alive(self.p): return {"SAFE": False, "why": "the program ended", "log": self.log.read_text().split("\n")}
        if not u.IsWindow(self.h): return {"SAFE": False, "why": "its window is gone, the program still runs", "log": self.log.read_text().strip()}
        now, bad = look(self.h), []
        for key in ("style", "ex", "owner", "placement"):
            if now[key] != self.was[key]: bad.append(f"{key} {hex(self.was[key]) if isinstance(self.was[key], int) else self.was[key]} -> {hex(now[key]) if isinstance(now[key], int) else now[key]}")
        seen = bool(u.IsWindowVisible(self.h)) and not (u.GetWindowLongPtrW(self.h, -16) & 0x40000000)
        r = now["placement"]["normal"]; text = words(self.h); reach = seen and (bool(u.IsIconic(self.h)) or on_screen(now["rect"]))
        return {"SAFE": bool(text and "unsaved words" in text and reach and not self.log.read_text().strip()), "as it was": not bad, "changed": bad, "reachable": reach, "minimised": bool(u.IsIconic(self.h)), "text kept": text, "log": self.log.read_text().strip()}
    def end(self):
        if alive(self.p): end(self.p)

class Hold:
    def __init__(self, way, jarvis, app, frame=(640, 90, 560, 420)):
        self.journal = base/f"held-{app.h}.json"; self.p = subprocess.Popen([sys.executable, str(Path(__file__).with_name("hold.py")), name, way, str(self.journal), str(jarvis.h), str(app.h), ",".join(map(str, frame))], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.first = self.read()
    def read(self): return self.p.stdout.readline().strip()
    def tell(self, *what): self.p.stdin.write(" ".join(map(str, what)) + "\n"); self.p.stdin.flush(); return self.read()
    def back(self): return subprocess.run([sys.executable, str(Path(__file__).with_name("hold.py")), name, "back", str(self.journal)], capture_output=True, text=True).stdout.strip()

def crash(way, state, who, big):
    j = Jarvis(); app = App(big=big); held = Hold(way, j, app); time.sleep(.8); type_in(app.h, "unsaved words "); time.sleep(.4)
    r = rect(app.h); inside = words(app.h)
    if state == "hidden": held.tell("hide")
    if state == "minimised": u.ShowWindowAsync(j.h, 6)
    time.sleep(.8)
    if who == "window": end(j.p)
    elif who == "service": end(j.service)
    elif who == "both": end(j.p, True); end(j.service, True)
    elif who == "everything": held.p.kill(); end(j.p, True); end(j.service, True)      # the keeper dies first: the worst order
    elif who == "keeper": held.p.kill()
    elif who == "close": u.PostMessageW(j.h, 0x0010, 0, 0); wait(lambda: not u.IsWindow(j.h) or not u.IsWindowVisible(j.h), 6)
    time.sleep(2.5); got = app.state()
    if who == "service": got["still held"] = rect(app.h) == r
    if who in ("everything", "keeper") and alive(app.p) and u.IsWindow(app.h): got["after the next start puts it back"] = (held.back(), {a: b for a, b in app.state().items() if a in ("SAFE", "as it was", "changed", "reachable")})
    print("CRASH", way, state, who, "maximised" if big else "normal", "|", held.first, "| typed while held:", inside, "|", json.dumps(got), flush=True)
    held.p.kill(); app.end(); j.end()

if __name__ == "__main__":
    try:
        for item in sys.argv[4:]:
            way, state, who, *big = item.split("-")
            try: crash(way, state, who, bool(big))
            except Exception as e: print("BENCH ERROR", item, repr(e), flush=True)
    finally:
        for p in mine.values():
            if alive(p): end(p, True)
