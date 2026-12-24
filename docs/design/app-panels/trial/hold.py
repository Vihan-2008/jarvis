"""Trial only. Holds one window of another program where a panel of JARVIS is, in one of four ways, and gives it back as it was.

  A  the real window, kept over the frame. Nothing about it is changed but its place.
  O  as A, and JARVIS's window is made its owner.
  B  the real window made a child of JARVIS's window.
  C  the real window out of view, and a live picture of it in the frame (Windows' own thumbnail) that passes clicks on.

A program of its own, so that it outlives JARVIS: python hold.py <desktop> <way> <journal> <jarvis window> <app window> <x,y,w,h in JARVIS's window>
Told on its input: show | hide | frame x y w h | go. What it found is written to the journal BEFORE anything is changed; `python hold.py <desktop> back <journal>` puts it back later."""
import ctypes, json, os, sys, threading, time
from ctypes import wintypes as w

u, k, dwm = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("dwmapi")
P = ctypes.c_void_p
LONG = ctypes.c_ssize_t
for name, back, args in (("GetWindowLongPtrW", LONG, [P, ctypes.c_int]), ("SetWindowLongPtrW", LONG, [P, ctypes.c_int, LONG]), ("GetParent", P, [P]), ("SetParent", P, [P, P]), ("GetWindow", P, [P, w.UINT]),
                         ("SetWindowPos", w.BOOL, [P, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, w.UINT]), ("ShowWindowAsync", w.BOOL, [P, ctypes.c_int]), ("IsWindow", w.BOOL, [P]), ("IsIconic", w.BOOL, [P]),
                         ("IsZoomed", w.BOOL, [P]), ("IsWindowVisible", w.BOOL, [P]), ("GetWindowRect", w.BOOL, [P, P]), ("GetClientRect", w.BOOL, [P, P]), ("ClientToScreen", w.BOOL, [P, P]), ("GetWindowPlacement", w.BOOL, [P, P]), ("SetWindowPlacement", w.BOOL, [P, P]),
                         ("OpenDesktopW", P, [w.LPCWSTR, w.DWORD, w.BOOL, w.DWORD]), ("SetThreadDesktop", w.BOOL, [P]), ("GetWindowThreadProcessId", w.DWORD, [P, P]), ("DefWindowProcW", LONG, [P, w.UINT, P, P]), ("PostMessageW", w.BOOL, [P, w.UINT, P, P])):
    f = getattr(u, name); f.restype, f.argtypes = back, args
u.SetProcessDpiAwarenessContext.argtypes = [P]; k.OpenProcess.restype = P
STYLE, EX, OWNER = -16, -20, -8
QUIET = 0x0010 | 0x4000 | 0x0200              # not activated, not waited for, its owner's place left alone

class Placement(ctypes.Structure): _fields_ = [("length", w.UINT), ("flags", w.UINT), ("show", w.UINT), ("min", w.POINT), ("max", w.POINT), ("normal", w.RECT)]

def place(h):
    p = Placement(); p.length = ctypes.sizeof(p); u.GetWindowPlacement(h, ctypes.byref(p)); r = p.normal
    return {"show": p.show, "flags": p.flags, "normal": [r.left, r.top, r.right, r.bottom]}
def rect(h): r = w.RECT(); u.GetWindowRect(h, ctypes.byref(r)); return [r.left, r.top, r.right, r.bottom]
def pid(h): p = w.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(p)); return p.value
def look(h):
    return {"window": h, "pid": pid(h), "style": u.GetWindowLongPtrW(h, STYLE) & 0xFFFFFFFF, "ex": u.GetWindowLongPtrW(h, EX) & 0xFFFFFFFF, "owner": u.GetWindow(h, 4) or 0, "placement": place(h), "rect": rect(h)}

def give_back(was, way):
    """Its place, size, style and state as they were. Only what this way changed is touched."""
    h = was["window"]
    if not u.IsWindow(h) or pid(h) != was["pid"]: return False
    if way == "B":
        u.ShowWindowAsync(h, 0); u.SetParent(h, None)
        u.SetWindowLongPtrW(h, STYLE, was["style"]); u.SetWindowLongPtrW(h, EX, was["ex"]); u.SetWindowPos(h, None, 0, 0, 0, 0, 0x37)
    if way == "O": u.SetWindowLongPtrW(h, OWNER, was["owner"])
    if u.IsIconic(h) and was["placement"]["show"] != 2:         # (a minimised window comes up first: a place given to it before that is not kept)
        u.ShowWindowAsync(h, 4); t = time.time()
        while u.IsIconic(h) and time.time() - t < 1: time.sleep(.01)
    p = Placement(); p.length = ctypes.sizeof(p); p.flags = 4 | was["placement"]["flags"]; p.show = was["placement"]["show"]; p.min = p.max = w.POINT(-1, -1); p.normal = w.RECT(*was["placement"]["normal"])
    if p.show == 1: p.show = 4                 # (shown as it was, without taking the keyboard)
    for _ in range(3):
        u.SetWindowPlacement(h, ctypes.byref(p)); t = time.time()
        while time.time() - t < .5:
            if place(h) == was["placement"]: return True
            time.sleep(.02)
    return True

class Holder:
    def __init__(self, way, journal, host, app, frame):
        self.way, self.journal, self.host, self.app, self.frame, self.shown, self.away, self.thumb, self.view = way, journal, host, app, frame, True, None, P(), None
        self.was = look(app); self.moves = []
        with open(journal + ".new", "w") as f: json.dump({"way": way, **self.was}, f); f.flush(); os.fsync(f.fileno())
        os.replace(journal + ".new", journal)                   # from here on it can be put back, whoever dies
        if self.was["placement"]["show"] == 3 and way != "C": u.ShowWindowAsync(app, 4); self.settle(lambda: not u.IsZoomed(app))
        if way == "O": u.SetWindowLongPtrW(app, OWNER, host)
        if way == "B":
            u.SetWindowLongPtrW(app, STYLE, LONG((self.was["style"] & ~0x80CF0000) | 0x40000000).value); u.SetParent(app, host); u.SetWindowPos(app, None, 0, 0, 0, 0, 0x37)
        if way == "C": self.picture()
        self.put()
    def settle(self, done, most=1.0):
        t = time.time()
        while not done() and time.time() - t < most: time.sleep(.01)
    def spot(self):
        p = w.POINT(0, 0); u.ClientToScreen(self.host, ctypes.byref(p)); x, y, a, b = self.frame; return (x, y, a, b) if self.way == "B" else (p.x + x, p.y + y, a, b)
    def put(self):
        away = not self.shown or (bool(u.IsIconic(self.host)) and self.way != "B")
        if away != self.away and self.way in "AB": u.ShowWindowAsync(self.app, (7 if self.way == "A" else 0) if away else (4 if self.way == "A" else 8))
        if away != self.away and self.way == "O" and not self.shown: u.ShowWindowAsync(self.app, 0)
        if away != self.away and self.way == "O" and self.shown and self.away: u.ShowWindowAsync(self.app, 8)
        self.away = away
        if self.way == "C": return self.show_picture()
        if away: return
        x, y, a, b = self.spot(); over = None; flags = QUIET
        if self.way == "A":                                       # just above JARVIS's window, and under whatever is above that
            above = u.GetWindow(self.host, 3)
            if above == self.app: flags |= 4
            else: over = above
        else: flags |= 4
        u.SetWindowPos(self.app, over, x, y, a, b, flags); self.moves.append(time.perf_counter())
    # ---- way C
    def picture(self):
        kind = ctypes.WINFUNCTYPE(LONG, P, w.UINT, P, P)
        def proc(h, m, a, b):
            if m in (0x0201, 0x0202, 0x0204, 0x0205, 0x0200, 0x020A): self.pass_on(m, a or 0, b or 0); return 0
            if m in (0x0100, 0x0101, 0x0102): u.PostMessageW(self.keys(), m, a, b); return 0
            return u.DefWindowProcW(h, m, a, b)
        self.proc = kind(proc)
        class Cls(ctypes.Structure): _fields_ = [("style", w.UINT), ("proc", kind), ("a", ctypes.c_int), ("b", ctypes.c_int), ("inst", P), ("icon", P), ("cur", P), ("back", P), ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]
        c = Cls(); c.proc = self.proc; c.name = "jarvis-trial-picture"; k.GetModuleHandleW.restype = P; c.inst = k.GetModuleHandleW(None); u.RegisterClassW(ctypes.byref(c))
        u.CreateWindowExW.restype = P; u.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4 + [P] * 4
        self.view = u.CreateWindowExW(0x80, c.name, "JARVIS trial picture", 0x80000000, 0, 0, 10, 10, self.host, None, c.inst, None)
        x, y, a, b = self.frame; u.SetWindowPos(self.app, None, -30000, -30000, a, b, QUIET | 4)
        dwm.DwmRegisterThumbnail.argtypes = [P, P, P]; self.code = dwm.DwmRegisterThumbnail(self.view, self.app, ctypes.byref(self.thumb)) & 0xFFFFFFFF
    def show_picture(self):
        x, y, a, b = self.spot(); u.SetWindowPos(self.view, None, x, y, a, b, 0x10 | 4 | (0x80 if self.away else 0x40)); self.moves.append(time.perf_counter())
        class Props(ctypes.Structure): _pack_ = 1; _fields_ = [("flags", w.DWORD), ("dest", w.RECT), ("src", w.RECT), ("op", ctypes.c_ubyte), ("vis", w.BOOL), ("client", w.BOOL)]
        p = Props(); p.flags = 1 | 8 | 4; p.dest = w.RECT(0, 0, a, b); p.op = 255; p.vis = True; dwm.DwmUpdateThumbnailProperties.argtypes = [P, P]; self.code2 = dwm.DwmUpdateThumbnailProperties(self.thumb, ctypes.byref(p)) & 0xFFFFFFFF
    def child_at(self, x, y):
        u.ChildWindowFromPointEx.restype = P; u.ChildWindowFromPointEx.argtypes = [P, w.POINT, w.UINT]
        r = rect(self.app); c = w.POINT(0, 0); u.ClientToScreen(self.app, ctypes.byref(c)); q = w.POINT(x + r[0] - c.x, y + r[1] - c.y); h = u.ChildWindowFromPointEx(self.app, q, 1) or self.app
        d = w.POINT(0, 0); u.ClientToScreen(h, ctypes.byref(d)); return h, x + r[0] - d.x, y + r[1] - d.y
    def keys(self): return self.child_at(40, 60)[0]
    def pass_on(self, m, a, b):
        x, y = ctypes.c_short(b & 0xFFFF).value, ctypes.c_short(b >> 16 & 0xFFFF).value; h, cx, cy = self.child_at(x, y); u.PostMessageW(h, m, a, (cy & 0xFFFF) << 16 | cx & 0xFFFF)
    # ----
    def go(self):
        ok = give_back(self.was, self.way)
        if ok:
            self.settle(lambda: place(self.app) == self.was["placement"], 3)
        if os.path.exists(self.journal): os.remove(self.journal)
        return ok

def say(*a): print(json.dumps(a), flush=True)

def main():
    u.SetProcessDpiAwarenessContext(P(-4)); desk = u.OpenDesktopW(sys.argv[1], 0, False, 0x10000000); assert desk and u.SetThreadDesktop(desk), ctypes.get_last_error()
    if sys.argv[2] == "back":
        was = json.load(open(sys.argv[3])); say("back", give_back(was, was["way"])); time.sleep(1); return
    way, host, app = sys.argv[2], int(sys.argv[4]), int(sys.argv[5]); t = time.perf_counter(); held = Holder(sys.argv[2], sys.argv[3], host, app, [int(n) for n in sys.argv[6].split(",")])
    me = k.GetCurrentThreadId(); told = []
    def listen():
        for line in sys.stdin: told.append(line.split()); u.PostThreadMessageW(me, 0x8000, 0, 0)
        told.append(["gone"]); u.PostThreadMessageW(me, 0x8000, 0, 0)
    threading.Thread(target=listen, daemon=True).start()
    hook = ctypes.WINFUNCTYPE(None, P, w.DWORD, P, w.LONG, w.LONG, w.DWORD, w.DWORD)
    seen = []
    def moved(_, event, h, obj, child, thread, at):
        if h == host and obj == 0 and event == 0x8001: told.append(["closed"]); u.PostThreadMessageW(me, 0x8000, 0, 0); return      # (JARVIS's window was closed, the program may go on)
        if h == host and obj == 0: seen.append(time.perf_counter()); held.put()
    # The pile of windows changed, or another window came to the front. JARVIS up: the app goes above it again. The app up: JARVIS comes along, right under it.
    def piled(_, event, h, obj, child, thread, at):
        if way == "B" or held.away or not held.shown: return
        up = held.view or held.app
        if event == 3 and h == held.app and way == "A": u.SetWindowPos(host, held.app, 0, 0, 0, 0, 0x4013)
        n = u.GetWindow(host, 3)
        while n and n != up: n = u.GetWindow(n, 3)
        if n != up: held.put()
    piles = hook(piled)
    keep = hook(moved); u.SetWinEventHook.argtypes = [w.DWORD, w.DWORD, P, hook, w.DWORD, w.DWORD, w.DWORD]; u.SetWinEventHook.restype = P
    hooks = [u.SetWinEventHook(a, b, None, keep, pid(host), 0, 0) for a, b in ((0x800B, 0x800B), (0x0016, 0x0017), (0x8001, 0x8001))] + [u.SetWinEventHook(a, a, None, piles, 0, 0, 0) for a in (0x8004, 0x0003)]
    process = k.OpenProcess(0x00100000, False, pid(host)); handles = (P * 1)(process); u.MsgWaitForMultipleObjects.argtypes = [w.DWORD, P, w.BOOL, w.DWORD, w.DWORD]
    if way == "O": held.put()
    say("held", round(time.perf_counter() - t, 3), [bool(x) for x in hooks], getattr(held, "code", None), getattr(held, "code2", None))
    m = w.MSG()
    while True:
        if u.MsgWaitForMultipleObjects(1, ctypes.byref(handles), False, 0xFFFFFFFF, 0x04FF) == 0:
            t = time.perf_counter(); ok = held.go(); say("JARVIS ended", ok, round(time.perf_counter() - t, 3)); return
        while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1): u.TranslateMessage(ctypes.byref(m)); u.DispatchMessageW(ctypes.byref(m))
        while told:
            what, *more = told.pop(0); t = time.perf_counter()
            if what == "show": held.shown = True; held.put()
            elif what == "hide": held.shown = False; held.put()
            elif what == "frame": held.frame = [int(n) for n in more]; held.put()
            elif what == "moves": say("moves", held.moves[-400:]); held.moves.clear(); continue
            elif what in ("go", "gone", "closed"): say("gave back", held.go(), round(time.perf_counter() - t, 3)); return
            say(what, round(time.perf_counter() - t, 3))
if __name__ == "__main__": main()
