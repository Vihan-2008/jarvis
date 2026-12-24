"""Trial only: what each way can do while nothing goes wrong. python tries.py <test install> <port> <editor.exe> <what>-<way> ..."""
import json, os, shutil, statistics as st, sys, time, urllib.request
import bench
from bench import *

def near(h, want, off=2): r = rect(h); return all(abs(a - b) <= off for a, b in zip(r, want))
def frame_at(j, f):
    p = w.POINT(0, 0); u.ClientToScreen(j.h, ctypes.byref(p)); return [p.x + f[0], p.y + f[1], p.x + f[0] + f[2], p.y + f[1] + f[3]]
def shown(way, app, held):
    """What stands in the frame: the app's own window, or the picture of it."""
    return next((h for h in tops(False) if cls(h) == "jarvis-trial-picture"), app.h) if way == "C" else app.h
def over(h, under):                                  # is h above the other in the pile of windows?
    pile = tops(False); return h in pile and pile.index(h) < pile.index(under)
def out(what, way, **more): print("TRY", what, way, json.dumps(more, default=str), flush=True)
u.GetForegroundWindow.restype = P; u.SetForegroundWindow.argtypes = [P]; u.WindowFromPoint.restype = P; u.WindowFromPoint.argtypes = [w.POINT]; u.GetAncestor.restype = P; u.GetAncestor.argtypes = [P, w.UINT]
F = (640, 90, 560, 420)

def follow(way):
    j = Jarvis(); app = App(); held = Hold(way, j, app, F); time.sleep(.6); h = shown(way, app, held); j.move(100, 60, 1280, 860); time.sleep(.6); late, lost = [], 0
    for i in range(60):
        j.move(100 + i * 6, 60 + i * 2, 1280, 860); t = time.perf_counter(); want = frame_at(j, F)
        while not near(h, want, 0) and time.perf_counter() - t < 1: pass
        took = (time.perf_counter() - t) * 1000; late.append(took); lost += took > 900; time.sleep(.012)
    held.tell("frame", 500, 120, 700, 500); time.sleep(.3); sized = near(h, frame_at(j, (500, 120, 700, 500)), 0)
    top_ok = over(h, j.h) if way != "B" else True; u.SetWindowPos(j.h, None, 0, 0, 0, 0, 0x13); t = time.perf_counter(); wait(lambda: over(h, j.h) if way != "B" else True, 1, .002); raised = round((time.perf_counter() - t) * 1000, 1); r = rect(h)
    hit = u.WindowFromPoint(w.POINT((r[0] + r[2]) // 2, (r[1] + r[3]) // 2)); root = u.GetAncestor(hit, 2) if hit else 0
    u.ShowWindowAsync(j.h, 6); time.sleep(.9); gone = bool(u.IsIconic(app.h)) or not u.IsWindowVisible(h); u.ShowWindowAsync(j.h, 9); time.sleep(.9); again = bool(u.IsWindowVisible(h)) and not u.IsIconic(h) and near(h, frame_at(j, (500, 120, 700, 500)), 0)
    held.tell("hide"); time.sleep(.5); hid = bool(u.IsIconic(app.h)) or not u.IsWindowVisible(h); held.tell("show"); time.sleep(.6); back = bool(u.IsWindowVisible(h)) and not u.IsIconic(h) and near(h, frame_at(j, (500, 120, 700, 500)), 0)
    codes = held.first; type_in(app.h, "unsaved words "); time.sleep(.3); held.tell("go"); time.sleep(.8); s = app.state()
    out("follow", way, first=codes, late_ms={"middle": round(st.median(late), 1), "slowest of 60": round(max(late), 1), "never": lost}, resized=sized, above=top_ok, above_again_ms=raised, press_reaches="the app" if hit and (root == app.h or way == "B" and hit in kids(j.h) and pid(hit) == app.p.pid) else f"{cls(hit) if hit else None}", with_minimise=(gone, again), hide_show=(hid, back), closed=("as it was" if s.get("as it was") else s.get("changed") or s))
    held.p.kill(); app.end(); j.end()

def menus(way):
    j = Jarvis(); app = App(); held = Hold(way, j, app, F); time.sleep(.6); fr = frame_at(j, F); got = {}
    for what, m in (("menu", 0x8002), ("dialog", 0x8001)):
        before = set(tops()); u.PostMessageW(app.h, m, 0, 0); new = wait(lambda: [h for h in tops() if h not in before and pid(h) == app.p.pid and rect(h)[2] - rect(h)[0] > 30], 3) or []; time.sleep(.3); rs = [rect(h) for h in new]
        got[what] = {"came": bool(new), "over the panel": any(r[0] < fr[2] and r[2] > fr[0] and r[1] < fr[3] and r[3] > fr[1] for r in rs), "on a screen": any(on_screen(r) for r in rs), "above JARVIS": all(over(h, j.h) for h in new) if new else None, "where": rs[:1], "frame": fr}
        if what == "dialog" and new:
            j.move(260, 120, 1280, 860); time.sleep(.4); got["JARVIS moved while the dialog was open"] = near(shown(way, app, held), frame_at(j, F), 0); u.PostMessageW(new[0], 0x0111, 2, 0); time.sleep(.4); got["dialog closed"] = not u.IsWindowVisible(new[0])
        else:
            for h in new: u.PostMessageW(h, 0x0100, 0x1B, 0); u.PostMessageW(app.h, 0x001F, 0, 0)
            time.sleep(.4)
    out("menus", way, **got, state={a: b for a, b in app.state().items() if a in ("log", "why")}); held.p.kill(); app.end(); j.end()

def page_time(port):
    t = time.perf_counter(); urllib.request.urlopen(f"http://127.0.0.1:{port+100}/json", timeout=9).read(); return round((time.perf_counter() - t) * 1000)
def hang(way):
    j = Jarvis(); app = App(); held = Hold(way, j, app, F); time.sleep(.6); ok = send(j.h, 0, most=3000)[0]; quiet = page_time(port); u.PostMessageW(app.h, 0x8004, 0, 0); time.sleep(.5); t = time.perf_counter(); alive_ = send(j.h, 0, most=12000)[0]; answers = round((time.perf_counter() - t) * 1000)
    t = time.perf_counter(); u.SetWindowPos(j.h, None, 200, 100, 1280, 860, 0x14); moved = round((time.perf_counter() - t) * 1000); t = time.perf_counter(); page = page_time(port); t = time.perf_counter(); keeper = held.tell("hide"); keeper_ms = round((time.perf_counter() - t) * 1000)
    out("hang", way, before=(bool(ok), quiet), JARVIS_answers=(bool(alive_), answers), JARVIS_moves_ms=moved, page_ms=page, keeper_ms=keeper_ms); held.p.kill(); app.end(); j.end()

def two(way):
    j = Jarvis(); a, b = App(), App(big=True); f1, f2 = (520, 80, 340, 400), (880, 80, 340, 400); h1, h2 = Hold(way, j, a, f1), Hold(way, j, b, f2); time.sleep(.7); first = near(a.h, frame_at(j, f1)), near(b.h, frame_at(j, f2)); j.move(200, 90, 1240, 820); time.sleep(.5); second = near(a.h, frame_at(j, f1)), near(b.h, frame_at(j, f2))
    both = way == "B" or (over(a.h, j.h) and over(b.h, j.h)); type_in(a.h, "unsaved words "); type_in(b.h, "unsaved words "); time.sleep(.3); h1.tell("go"); time.sleep(.5); still = near(b.h, frame_at(j, f2)); end(j.p); time.sleep(2); out("two", way, placed=first, moved=second, above=both, other_stays=still, after=[x.state().get("as it was") for x in (a, b)], safe=[x.state()["SAFE"] for x in (a, b)]); h1.p.kill(); h2.p.kill(); a.end(); b.end(); j.end()

class Other(App):
    def __init__(self, *command, most=25):
        self.log = base/"other.log"; self.log.write_text(""); before = set(tops()); t = time.time(); self.p = run(*command); size = lambda h: rect(h)[2] - rect(h)[0] > 200 and rect(h)[3] - rect(h)[1] > 150
        self.h = wait(lambda: next((h for h in tops() if h not in before and size(h) and title(h)), None), most); self.took = round(time.time() - t, 1); time.sleep(1.5); self.same = bool(self.h) and pid(self.h) == self.p.pid; self.was = look(self.h) if self.h else None
def kinds(way):
    j = Jarvis(); chrome, edge = r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"; page = "data:text/html,<title>Made-up page</title><h1>Made-up page</h1><textarea autofocus></textarea>"
    fresh = lambda n: f"--user-data-dir={base/('profile-'+n+str(time.time_ns()))}"; c = fresh("c"); flags = ["--no-first-run", "--no-default-browser-check", "--disable-sync", "--new-window"]
    for name, command in (("charmap", [r"C:\Windows\System32\charmap.exe"]), ("Chrome", [chrome, c, *flags, page]), ("Chrome, second window, same profile", [chrome, c, *flags, page]), ("Edge", [edge, fresh("e"), *flags, page])):
        try:
            app = Other(*command)
            if not app.h: out("kinds", way, app=name, found=False); continue
            was = look(app.h); held = Hold(way, j, app, F); time.sleep(1.2); fr = frame_at(j, F); r = rect(app.h); j.move(180, 80, 1260, 850); time.sleep(.6); moved = rect(app.h); want = frame_at(j, F); time.sleep(.2); held.tell("hide"); time.sleep(.5); held.tell("show"); time.sleep(.7); shown_ = near(app.h, want); held.tell("go"); time.sleep(1.2); now = look(app.h) if u.IsWindow(app.h) else {}
            out("kinds", way, app=name, found_in_s=app.took, window_of_the_started_process=app.same, fits=[a - b for a, b in zip(r, fr)], after_move=[a - b for a, b in zip(moved, want)], hide_show=shown_, given_back={a: now.get(a) == was[a] for a in ("style", "ex", "owner", "placement")}); held.p.kill()
        except Exception as e: out("kinds", way, app=name, error=repr(e))
        j.move(100, 60, 1280, 860); time.sleep(.3)
    j.end()

def click(way):
    j = Jarvis(); app = App(); held = Hold(way, j, app, F); time.sleep(.6); h = shown(way, app, held); edit = next(c for c in kids(app.h) if "EDIT" in cls(c).upper()); type_in(app.h, "0123456789"); time.sleep(.3); spot = lambda: send(edit, 0x00B0)[1] & 0xFFFF; a = spot()
    target = h if way == "C" else edit; y = 60 if way == "C" else 12
    for m, b in ((0x0201, 1), (0x0202, 0)): u.PostMessageW(target, m, b, y << 16 | 45)
    time.sleep(.3); b = spot(); [u.PostMessageW(target, 0x0102, ord(ch), 0) for ch in "XY"]; time.sleep(.3); out("click", way, caret=(a, b), text=words(app.h), first=held.first); held.p.kill(); app.end(); j.end()

def find(way):
    """One that allows a single window: started again while it runs, nothing new comes. The one there is has to be found by its program."""
    app = App("one"); before = set(tops()); p = run(editor, app.name, app.log, "one"); time.sleep(2); new = [h for h in tops() if h not in before]; image = lambda q: next((t.split('"')[1] for t in subprocess.run(["tasklist", "/FO", "CSV", "/NH", "/FI", f"PID eq {q}"], capture_output=True, text=True).stdout.splitlines() if '"' in t), "")
    size = lambda h: rect(h)[2] - rect(h)[0] > 200 and title(h)
    same = [h for h in tops() if size(h) and pid(h) in mine and image(pid(h)).lower() == editor.name.lower()]; out("find", way, second_start_ended=not alive(p), new_windows=[(cls(h), rect(h)) for h in new], found_by_program=same == [app.h], log=app.log.read_text().strip()); app.end()

def pile(way):
    """JARVIS is clicked and comes up: without the keeper the app is buried, with it the app is above again. And another window over both stays over both."""
    j = Jarvis(); app, other = App(), App(); top = lambda h: (u.SetWindowPos(h, -1, 0, 0, 0, 0, 0x213), u.SetWindowPos(h, -2, 0, 0, 0, 0, 0x213));   # (from the background only this really brings a window up)
    top(app.h); time.sleep(.3); top(j.h); time.sleep(.5); buried = over(j.h, app.h); held = Hold(way, j, app, F); time.sleep(.5); raised = []
    for _ in range(20):
        top(j.h); t = time.perf_counter(); wait(lambda: over(app.h, j.h), 2, .0005); raised.append((time.perf_counter() - t) * 1000); time.sleep(.1)
    ok = over(app.h, j.h); top(other.h); time.sleep(.5); both_under = over(other.h, app.h) and over(app.h, j.h); front = {}
    for name, h in (("JARVIS", j.h), ("the app", app.h)):                     # a real switch to the front, where this desktop allows it
        top(other.h); time.sleep(.3); u.SetForegroundWindow(P(h)); time.sleep(.6); front[name] = {"came to the front": u.GetForegroundWindow() == h, "app over JARVIS": over(app.h, j.h), "JARVIS over the other": over(j.h, other.h), "app over the other": over(app.h, other.h)}
    out("pile", way, buried_without_the_keeper=buried, above_again_ms=(round(st.median(raised), 1), round(max(raised), 1)), still_above=ok, another_window_covers_both=both_under, front=front); held.p.kill(); app.end(); other.end(); j.end()

def scale(way):
    """JARVIS's own page scaled: is the frame, measured in the page, still where the window goes?"""
    for s in ("1.25", "1.5", "2"):
        j = Jarvis(f"--force-device-scale-factor={s}"); got = subprocess.run(["node", "-e", "const p=+process.argv[1];(async()=>{const l=await(await fetch('http://127.0.0.1:'+p+'/json')).json();const s=new WebSocket(l.find(x=>x.type==='page').webSocketDebuggerUrl);s.onopen=()=>s.send(JSON.stringify({id:1,method:'Runtime.evaluate',params:{returnByValue:true,expression:\"(()=>{const d=document.createElement('div');d.id='trial-frame';d.style.cssText='position:fixed;right:40px;top:90px;width:360px;height:260px;background:#f0f;z-index:99999';document.body.append(d);const r=d.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(v=>Math.round(v*devicePixelRatio)).concat(devicePixelRatio)})()\"}}));s.onmessage=m=>{console.log(JSON.stringify(JSON.parse(m.data).result.result.value));process.exit()}})()", str(port + 100)], capture_output=True, text=True, timeout=20).stdout.strip()
        f = json.loads(got); app = App(); held = Hold(way, j, app, f[:4]); time.sleep(.7); picture(j.h, base/"pics"/f"scale-{s}.png"); out("scale", way, scale=s, frame=f, fits=near(app.h, frame_at(j, f[:4]), 0), dpi=(u.GetDpiForWindow(P(j.h)), u.GetDpiForWindow(P(app.h)))); held.p.kill(); app.end(); j.end()

def picture(h, to):
    from PIL import Image
    g = ctypes.WinDLL("gdi32"); r = rect(h); W, H = r[2] - r[0], r[3] - r[1]
    for f in (u.GetWindowDC, g.CreateCompatibleDC, g.CreateCompatibleBitmap): f.restype = P
    dc = P(u.GetWindowDC(P(h))); m = P(g.CreateCompatibleDC(dc)); b = P(g.CreateCompatibleBitmap(dc, W, H)); g.SelectObject(m, b); ok = u.PrintWindow(P(h), m, 2); head = (ctypes.c_char*40).from_buffer_copy(__import__("struct").pack("<IiiHHIIiiII", 40, W, -H, 1, 32, 0, 0, 0, 0, 0, 0)); data = ctypes.create_string_buffer(W*H*4); g.GetDIBits(m, b, 0, H, data, head, 0)
    image = Image.frombuffer("RGB", (W, H), data.raw, "raw", "BGRX", 0, 1); image.save(to); return ok, len(image.getcolors(1 << 24) or [])
def looks(way):
    j = Jarvis(); app = App(); held = Hold(way, j, app, F); time.sleep(1); pics = base/"pics"; got = {"JARVIS": picture(j.h, pics/f"looks-{way}-jarvis.png"), "app": picture(app.h, pics/f"looks-{way}-app.png")}
    if way == "C": got["picture"] = picture(shown(way, app, held), pics/"looks-C-picture.png")
    out("looks", way, **got, first=held.first); held.p.kill(); app.end(); j.end()

if __name__ == "__main__":
    try:
        for item in sys.argv[4:]:
            what, way = item.split("-")
            try: globals()[what](way)
            except Exception as e: out(what, way, BENCH_ERROR=repr(e))
            for p in list(mine.values()):
                if alive(p): end(p, True)
            time.sleep(1)
    finally:
        for p in mine.values():
            if alive(p): end(p, True)
