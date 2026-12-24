"""The real keeper (jcc/appkeep.py) with JARVIS's real window and the test editor, on a desktop nobody sees.
python keep.py <test install> <port> <editor.exe> <what> ...   It never touches a window of a program it did not start."""
import json, queue, sys, threading, time
import bench
from bench import *
from tries import near, frame_at, over
ROOT = Path(__file__).resolve().parents[4]
F = (640, 90, 560, 420)
START = ("import ctypes,sys,runpy;u=ctypes.WinDLL('user32');P=ctypes.c_void_p;u.OpenDesktopW.restype=P;d=u.OpenDesktopW(sys.argv[1],0,False,0x10000000);u.SetThreadDesktop.argtypes=[P];"
         "assert u.SetThreadDesktop(d);sys.path.insert(0,sys.argv[2]);sys.argv=['appkeep',sys.argv[3]];runpy.run_module('jcc.appkeep',run_name='__main__')")

class Keep:
    def __init__(self, note):
        self.note, self.seen, self.news = note, [], queue.Queue()
        self.p = subprocess.Popen([sys.executable, "-B", "-c", START, bench.name, str(ROOT), str(note)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(base/"keeper.err", "a"), text=True)
        threading.Thread(target=self.listen, daemon=True).start(); self.ready = self.get("ready", 10)
    def listen(self):
        for line in self.p.stdout: got = json.loads(line); self.seen.append(got); self.news.put(got)
    def get(self, what, most=4.0):
        end_ = time.time() + most
        while time.time() < end_:
            try: got = self.news.get(timeout=max(.01, end_ - time.time()))
            except queue.Empty: return None
            if got["e"] == what: return got
    def tell(self, **what): self.p.stdin.write(json.dumps(what) + "\n"); self.p.stdin.flush()
    def hold(self, app, j, frame=F, show=True, ident="a"): self.tell(do="hold", id=ident, window=app.h, host=j.h, frame=frame, show=show); return self.get("held", 3)
    def frame(self, frame, show=True, ident="a"): self.tell(do="frame", id=ident, frame=frame, show=show); time.sleep(.45)
    def stop(self):
        if self.p.poll() is None: self.p.kill()
def seen_at(h):                                     # what a person sees of the window: without its empty border
    r = w.RECT(); hold.dwm.DwmGetWindowAttribute(P(h), 9, ctypes.byref(r), 16); return [r.left, r.top, r.right, r.bottom]
def fits(h, j, f, off=2): return all(abs(a - b) <= off for a, b in zip(seen_at(h), frame_at(j, f)))
def dialogs(app): return [h for h in tops() if h != app.h and pid(h) == app.p.pid and cls(h) == "#32770"]
def out(name, **more): print("KEEP", name, json.dumps(more, default=str), flush=True)
def button(d, ident): u.PostMessageW(d, 0x0111, ident, 0)
def raise_(h):
    for z in (-1, -2): u.SetWindowPos(P(h), P(z), 0, 0, 0, 0, 0x13)

def basic():
    j = Jarvis(); app = App(); k_ = Keep(base/"held.json"); t = time.time(); held = k_.hold(app, j); took = round(time.time() - t, 2); time.sleep(.3)
    r = {"held": held, "took": took, "fits": fits(app.h, j, F), "over": over(app.h, j.h), "not made always on top": not look(app.h)["ex"] & 8}
    k_.frame(F, False); r["covered: under JARVIS, still a normal window"] = (not over(app.h, j.h), bool(u.IsWindowVisible(app.h)), not u.IsIconic(app.h))
    raise_(app.h); time.sleep(.4); r["brought up while covered: goes back under"] = not over(app.h, j.h)
    k_.frame((500, 120, 700, 500)); r["bigger"] = fits(app.h, j, (500, 120, 700, 500)), over(app.h, j.h)
    raise_(j.h); time.sleep(.3); r["JARVIS brought up: app over it again"] = over(app.h, j.h)
    j.move(100, 60, 1200, 800); time.sleep(.4); r["follows"] = fits(app.h, j, (500, 120, 700, 500))
    u.ShowWindowAsync(j.h, 6); time.sleep(.8); r["minimised with it"] = bool(u.IsIconic(app.h)); u.ShowWindowAsync(j.h, 9); time.sleep(.9); r["and back"] = fits(app.h, j, (500, 120, 700, 500)), over(app.h, j.h)
    u.SetWindowPos(app.h, None, 20, 20, 500, 400, 0x14); time.sleep(.6); r["moved by itself: put back"] = fits(app.h, j, (500, 120, 700, 500))
    u.ShowWindowAsync(app.h, 3); r["its Maximise"] = k_.get("max", 2); time.sleep(.6); r["still in the frame"] = fits(app.h, j, (500, 120, 700, 500)), not u.IsZoomed(app.h)
    type_in(app.h, "unsaved words "); time.sleep(.3); k_.tell(do="give", id="a", how="behind"); r["given"] = k_.get("gone"); time.sleep(.3); s = app.state(); r["as it was"] = s["as it was"], s["changed"]; r["behind JARVIS"] = not over(app.h, j.h); r["note gone"] = not (base/"held.json").exists()
    k_.hold(app, j, ident="b"); k_.tell(do="give", id="b", how="front"); k_.get("gone"); time.sleep(.3); r["in front"] = over(app.h, j.h), app.state()["as it was"]
    k_.hold(app, j, ident="c"); time.sleep(.3); u.ShowWindowAsync(app.h, 6); r["its Minimise"] = k_.get("gone"); time.sleep(.5); r["stays minimised, own place kept"] = bool(u.IsIconic(app.h)), place(app.h)["normal"] == app.was["placement"]["normal"]
    out("basic", **r); k_.stop(); app.end(); j.end()

def save():
    """The app's own X: its question must be seen and answered, also with JARVIS on top, and larger than the panel."""
    for flags in ("ask", "ask-long"):
        j = Jarvis(); app = App(flags); k_ = Keep(base/"held.json"); k_.hold(app, j); time.sleep(.4); r = {}
        u.PostMessageW(app.h, 0x0010, 0, 0); d = (wait(lambda: dialogs(app), 3) or [None])[0]; time.sleep(.4); q, f = seen_at(d), frame_at(j, F)
        r["the question"] = [q[2] - q[0], q[3] - q[1]]; r["larger than the panel"] = q[2] - q[0] > F[2] or q[3] - q[1] > F[3]; r["order: question, app, JARVIS"] = over(d, app.h), over(app.h, j.h)
        raise_(j.h); time.sleep(.4); r["after JARVIS is brought up"] = over(d, app.h), over(app.h, j.h)
        mid = w.POINT((q[0] + q[2]) // 2, (q[1] + q[3]) // 2); r["a press there reaches it"] = u.GetAncestor(u.WindowFromPoint(mid), 2) == d
        k_.frame(F, False); r["covered: both under JARVIS"] = not over(d, j.h), not over(app.h, j.h); k_.frame(F, True); r["uncovered"] = over(d, app.h), over(app.h, j.h)
        button(d, 2); time.sleep(.5); r["Cancel: still held"] = not k_.get("gone", .3), fits(app.h, j, F)
        k_.frame(F, False); u.PostMessageW(app.h, 0x0010, 0, 0); r["a question while covered is told"] = k_.get("asks", 3); d = dialogs(app)[0]; r["and not over JARVIS"] = not over(d, j.h); k_.frame(F, True); r["then seen"] = over(d, j.h)
        button(d, 6); r["Yes: it closes, the panel is told"] = k_.get("gone", 4); r["note gone"] = not (base/"held.json").exists(); out("save " + flags, **r); k_.stop(); app.end(); j.end()

def itself():
    j = Jarvis(); k_ = Keep(base/"held.json"); r = {}
    a = App("ask"); k_.hold(a, j); u.PostMessageW(a.h, 0x8005, 0, 0); r["closes itself"] = k_.get("gone", 4), k_.p.poll()
    b = App(); k_.hold(b, j, ident="b"); end(b.p); r["it crashes"] = k_.get("gone", 4)
    c = App("tray"); k_.hold(c, j, ident="c"); u.PostMessageW(c.h, 0x0010, 0, 0); r["its X only hides it"] = k_.get("gone", 4); time.sleep(.4); r["stays hidden"] = not u.IsWindowVisible(c.h); u.PostMessageW(c.h, 0x8007, 0, 0); time.sleep(.6); r["shown again by its owner: own place"] = c.state().get("as it was"), c.state().get("changed")
    d = App(); k_.hold(d, j, ident="d"); u.PostMessageW(d.h, 0x8006, 0, 0); two = wait(lambda: next((h for h in tops() if title(h).startswith("Second of")), None), 3); time.sleep(.4); r["a second window"] = {"left alone at": rect(two)[:2], "first still fits": fits(d.h, j, F)}
    k_.tell(do="give", id="d", how="behind"); k_.get("gone"); e = App("least"); held = k_.hold(e, j, ident="e"); r["too large"] = {"held": held, "told": next((x for x in k_.seen if x["e"] == "big"), None), "not over JARVIS": not over(e.h, j.h)}
    j.move(20, 20, 1500, 900); k_.frame((60, 80, 1000, 620), ident="e"); r["fits when bigger"] = k_.get("held", 2), fits(e.h, j, (60, 80, 1000, 620)), over(e.h, j.h)
    k_.tell(do="give", id="e", how="behind"); k_.get("gone"); g = App("fixed"); r["one size only"] = k_.hold(g, j, (600, 90, 600, 450), ident="g"); time.sleep(.3); q, f_ = seen_at(g.h), frame_at(j, (600, 90, 600, 450)); r["in the middle"] = [q[0] - f_[0], f_[2] - q[2], q[1] - f_[1], f_[3] - q[3]], [q[2] - q[0], q[3] - q[1]]
    out("itself", **r); k_.stop(); [x.end() for x in (a, b, c, d, e, g)]; j.end()

def crash_(who, state, big):
    j = Jarvis(); app = App(big=big); note = base/f"note{app.h}.json"; k_ = Keep(note); k_.hold(app, j); time.sleep(.5); type_in(app.h, "unsaved words "); time.sleep(.3)
    if state == "covered": k_.frame(F, False)
    if state == "minimised": u.ShowWindowAsync(j.h, 6); time.sleep(.8)
    if who == "window": end(j.p)
    elif who == "quit": k_.p.stdin.close()
    elif who == "close": u.PostMessageW(j.h, 0x0010, 0, 0); wait(lambda: not u.IsWindow(j.h), 6)
    elif who == "keeper": k_.p.kill()
    elif who == "everything": k_.p.kill(); end(j.p, True); end(j.service, True)
    on_top = bool(look(app.h)["ex"] & 8); time.sleep(1.5); got = {"always on top": on_top, **app.state()}; more = {}
    if who in ("keeper", "everything"): n = Keep(note); more["put back at the next start"] = n.ready, app.state().get("as it was"), app.state().get("changed"); n.stop()
    out(f"crash {who} {state} {'maximised' if big else 'normal'}", **{a: b for a, b in got.items() if a != "text kept"}, text="unsaved words" in (got.get("text kept") or ""), **more); k_.stop(); app.end(); j.end()
def crash():
    for big in ((False,) if "half" in sys.argv else (True,) if "other" in sys.argv else (False, True)):
        for who, state in (("window", "shown"), ("window", "covered"), ("window", "minimised"), ("quit", "shown"), ("close", "covered"), ("keeper", "shown"), ("everything", "covered"), ("everything", "minimised")): crash_(who, state, big)

def left():
    """Left over after everything died: only the same window, and only where it was left."""
    j = Jarvis(); r = {}
    for what in ("moved since", "another window with its number", "the program was started again"):
        app = App(); note = base/f"note{app.h}.json"; k_ = Keep(note); k_.hold(app, j); time.sleep(.4); k_.p.kill(); time.sleep(.3)
        if what == "moved since": u.SetWindowPos(app.h, None, 30, 40, 640, 470, 0x14)
        else:
            row = json.loads(note.read_text()); row[0]["class" if "number" in what else "started"] = "Other" if "number" in what else 5; note.write_text(json.dumps(row))
        time.sleep(.3); before = rect(app.h); n = Keep(note); r[what] = {"left alone": rect(app.h) == before, "put back": n.ready["back"], "note gone": not note.exists()}; n.stop(); app.end()
    note = base/"broken.json"; note.write_text("[{\"window\": 1}, 5, {\"window\": \"x\"}"); n = Keep(note); r["a broken note"] = n.ready; n.stop(); out("left", **r); j.end()

def pair():
    """Alt+Tab cannot be pressed on a desktop nobody sees. What the keeper does when Windows says the app came to the front is
    run by hand, with another program's window in between, and what it does itself is counted: a loop would never end."""
    sys.path.insert(0, str(ROOT)); from jcc import appkeep
    j = Jarvis(); app, other = App(), App(); said = []; k_ = appkeep.Keeper(base/"held.json", said.append); m = w.MSG(); did = [0]; real = k_.screen.move
    def counted(*a): did[0] += 1; real(*a)
    k_.screen.move = counted
    def pump(seconds):
        t = time.time()
        while time.time() - t < seconds:
            while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1): u.TranslateMessage(ctypes.byref(m)); u.DispatchMessageW(ctypes.byref(m))
            for held in list(k_.apps.values()):
                if held.until and held.until <= time.monotonic(): k_.look_again(held)
            time.sleep(.005)
    k_.tell({"do": "hold", "id": "a", "window": app.h, "host": j.h, "frame": F, "show": True}); pump(.5); r = {"held": said[-1:]}
    raise_(other.h); pump(.3); r["another program in front of both"] = over(other.h, app.h), over(app.h, j.h); did[0] = 0
    raise_(app.h); pump(.3); r["the app up, the other program still over JARVIS"] = over(app.h, other.h), over(other.h, j.h)
    k_.piled(3, app.h); pump(.4); r["app in front: JARVIS right under it"] = over(app.h, j.h), over(j.h, other.h); r["moves made, then quiet"] = did[0]; did[0] = 0; pump(1); r["in the next second"] = did[0]
    raise_(other.h); pump(.3); raise_(j.h); pump(.4); r["JARVIS in front: app over it"] = over(app.h, j.h), over(j.h, other.h); did[0] = 0; pump(1); r["in the second after"] = did[0]
    k_.tell({"do": "frame", "id": "a", "frame": F, "show": False}); pump(.2); raise_(other.h); raise_(app.h); k_.piled(3, app.h); pump(.4); r["covered, the app chosen: JARVIS seen, app under it"] = over(j.h, app.h), over(j.h, other.h)
    k_.tell({"do": "give", "id": "a", "how": "behind"}); out("pair", **r); app.end(); other.end(); j.end()

if __name__ == "__main__":
    try:
        for item in [a for a in sys.argv[4:] if a not in ("half", "other")]:
            try: globals()[item]()
            except Exception as e:
                import traceback; traceback.print_exc(); print("BENCH ERROR", item, repr(e), flush=True)
    finally:
        for p in mine.values():
            if alive(p): end(p, True)
