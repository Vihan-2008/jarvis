"""All of it together: what is typed in JARVIS's real window, its service, the keeper and the test editor, on a desktop nobody sees.
TRIAL_SERVICE=serve_ap.py python -B whole.py <test install> <port> <editor.exe> <what> ..."""
import json, struct, sys
import keep, bench
from keep import *
BODY = "document.querySelector('.nv-pull.app .nv-pull-body')"
SIZE = "[...document.querySelectorAll('.nv-pull.app .nv-pull-head button')].at(-2)"          # (bigger, and smaller again)
class Page:
    def __init__(self, bridge="bridge.mjs", port=port):
        self.p = subprocess.Popen(["node", str(S/bridge), str(port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"); self.read()
    def read(self):
        got = json.loads(self.p.stdout.readline() or '{"error":"the page is gone"}')
        if "error" in got: raise RuntimeError(got["error"])
        return got.get("v")
    def ask(self, **q): self.p.stdin.write(json.dumps(q) + "\n"); self.p.stdin.flush(); return self.read()
    def js(self, c): return self.ask(do="js", c=c)
    def press(self, c): return self.ask(do="press", c=c)
    def mouse(self, type, x, y, **more): return self.ask(do="mouse", e=dict(type=type, x=x, y=y, **more))
    def until(self, c, most=10): return wait(lambda: self.js(c), most, .08)
    def say(self, text):
        self.until("!document.querySelector('#send').disabled&&!document.body.classList.contains('nv-working')", 12)
        self.js(f"(()=>{{const c=document.querySelector('#message');c.value={json.dumps(text)};c.dispatchEvent(new Event('input',{{bubbles:true}}));document.querySelector('#send').click()}})()")
    def end(self): self.p.kill()

class Whole:
    def __init__(self, talk=True, size=(20, 10, 1280, 800), flags="", fresh=True, args=()):
        (base/"flags.txt").write_text(flags); self.j = Jarvis(*args); self.j.move(*size); self.page = Page()
        self.page.until("!!window.Nova?.apps&&!!window.Nova?.setVoice", 20); time.sleep(.8)
        self.page.js("[...document.querySelectorAll('button')].find(x=>x.textContent.trim()==='Skip setup')?.click()"); time.sleep(.6)
        if talk: self.page.js("void Nova.setVoice(true)"); time.sleep(1)
    def news(self): return max(base.glob("serve*.log"), key=lambda f: f.stat().st_mtime).read_text("utf-8")
    def editor(self): return next((h for h in tops(False) if title(h) in ("Test Editor", "*Test Editor") and pid(h) != self.j.p.pid), None)
    def held(self, most=20): return wait(lambda: self.page.js("(Nova.apps.held()[0]||{}).show===true") and self.editor() and over(self.editor(), self.j.h) and self.fits(self.editor()) and self.editor(), most)
    def body(self): return json.loads(self.page.js(f"(()=>{{const r={BODY}.getBoundingClientRect(),d=devicePixelRatio;return JSON.stringify([r.left*d,r.top*d,r.width*d,r.height*d].map(Math.round))}})()"))
    def fits(self, h): return fits(h, self.j, self.body())
    def shot(self, name):
        from PIL import Image
        g = ctypes.WinDLL("gdi32"); g.CreateCompatibleDC.restype = g.CreateCompatibleBitmap.restype = u.GetWindowDC.restype = P; x0, y0, x1, y1 = rect(self.j.h); out_ = Image.new("RGB", (x1 - x0, y1 - y0))
        for h in reversed(tops()):
            if u.IsIconic(h) or not (h == self.j.h or pid(h) != self.j.p.pid and ("itor" in title(h) or title(h) == "Paint") or cls(h) == "#32770"): continue
            r = rect(h); W, H = r[2] - r[0], r[3] - r[1]; dc = P(u.GetWindowDC(P(h))); m = P(g.CreateCompatibleDC(dc)); b = P(g.CreateCompatibleBitmap(dc, W, H)); g.SelectObject(m, b); u.PrintWindow(P(h), m, 2)
            head = (ctypes.c_char*40).from_buffer_copy(struct.pack("<IiiHHIIiiII", 40, W, -H, 1, 32, 0, 0, 0, 0, 0, 0)); data = ctypes.create_string_buffer(W*H*4); g.GetDIBits(m, b, 0, H, data, head, 0)
            pic = Image.frombuffer("RGB", (W, H), data.raw, "raw", "BGRX", 0, 1); s = seen_at(h); out_.paste(pic.crop((s[0]-r[0], s[1]-r[1], s[2]-r[0], s[3]-r[1])), (s[0]-x0, s[1]-y0)); g.DeleteObject(b); g.DeleteDC(m)
        (base/"pics").mkdir(exist_ok=True); out_.save(base/"pics"/(name + ".png"))
    def end(self):
        log = self.page.ask(do="log") if self.page.p.poll() is None else []; self.page.end(); self.j.end()
        if log: print("PAGE ERRORS", log[:5], flush=True)
    def last(self): return [line for line in self.news().splitlines() if line.startswith(("APP", "OPENED", "BROUGHT", "Traceback")) or "Error" in line]

def out(name, **more): print("WHOLE", name, json.dumps(more, default=str, indent=1), flush=True)

CONTROLS = "[...document.querySelectorAll('.nv-voice-controls button, #nv-captions button, #message, #send')]"
def free_of(a, h):
    """No control that a person needs is under the app's window: the page's own controls against the app's rectangle."""
    box, zoom = keep.frame_at(a.j, (0, 0, 10, 10)), a.page.js("devicePixelRatio"); s = seen_at(h); bad = []
    for name, x, y, X, Y in json.loads(a.page.js("JSON.stringify([...document.querySelectorAll('button,textarea,input,[role=dialog],[role=alertdialog]')].filter(e=>e.checkVisibility({checkOpacity:true,checkVisibilityCSS:true})&&!e.closest('.nv-pull-body')).map(e=>{const r=e.getBoundingClientRect();return [e.getAttribute('aria-label')||e.innerText||e.id||e.tagName,r.left,r.top,r.right,r.bottom]}).filter(r=>r[3]>r[1]&&r[4]>r[2]))")):
        l, t, r_, b = box[0] + x*zoom, box[1] + y*zoom, box[0] + X*zoom, box[1] + Y*zoom
        if l < s[2]-1 and r_ > s[0]+1 and t < s[3]-1 and b > s[1]+1: bad.append(name[:40])
    return bad

def first():
    """Asked for in words, held in the panel, made bigger and put away; a second time it is taken, not started again."""
    a = Whole(); r = {}; t = time.time(); a.page.say("open test editor as a panel"); h = a.held(); r["seconds"] = round(time.time() - t, 1); r["held"] = bool(h); time.sleep(.5)
    if not h: a.shot("first"); r["page"] = a.page.js("JSON.stringify(Nova.apps.held())"); r["log"] = a.last(); out("first", **r); return a.end()
    r["in the panel's body"] = a.fits(h); r["under it"] = free_of(a, h); type_in(h, "unsaved words "); time.sleep(.3); a.shot("first")
    a.page.press(SIZE); time.sleep(1.2); wait(lambda: a.fits(h) and over(h, a.j.h), 4); r["bigger"] = a.fits(h), over(h, a.j.h), a.body(), free_of(a, h); a.shot("bigger")
    a.page.say("make it smaller"); time.sleep(1.5); r["smaller"] = a.fits(h), over(h, a.j.h), a.body()
    a.page.say("put it away"); time.sleep(1.5); r["put away"] = {"still open": bool(u.IsWindow(h)), "under JARVIS": not over(h, a.j.h), "panel gone": a.page.js(f"!{BODY}"), "at": rect(h), "text": words(h)}
    a.page.say("bring it back"); again = a.held(8); time.sleep(.3); r["brought back"] = again == h, bool(again) and a.fits(h); r["started once"] = a.news().count("OPENED Test Editor")
    a.page.press("document.querySelector('.nv-app-back')"); time.sleep(1.5); r["given back with its button"] = {"over JARVIS": over(h, a.j.h), "panel gone": a.page.js(f"!{BODY}"), "text": words(h)}; r["note gone"] = not list((base/"state").glob("app-panels*"))
    r["log"] = a.last(); out("first", **r); a.end()

def asked():
    """A question of JARVIS's own while an app is held: seen, pressed with the mouse, and the app is back afterwards."""
    for size, more in (((20, 10, 1280, 800), ""), ((20, 10, 1280, 800), "big"), ((20, 10, 900, 640), ""), ((20, 10, 480, 600), "")):
        a = Whole(size=size); r = {}; a.page.say("open test editor as a panel"); h = a.held(); r["held"] = bool(h)
        if not h: a.shot(f"asked-{size[2]}{more}-not"); r["page"] = a.page.js("JSON.stringify(Nova.apps.held())"); r["log"] = a.last(); out(f"asked {size[2]} {more}", **r); a.end(); continue
        if more: a.page.press(SIZE); time.sleep(1.5)
        r["controls under the app"] = free_of(a, h); a.shot(f"held-{size[2]}{more}"); a.page.say("delete the file please")
        yes = "[...document.querySelectorAll('button')].find(b=>/^(Yes|Allow|Approve|Do it|Delete)/i.test(b.innerText.trim())&&b.checkVisibility()&&b.offsetWidth)"
        r["asked"] = bool(a.page.until(f"!!({yes})", 8)); time.sleep(1.2); a.shot(f"asked-{size[2]}{more}")
        if r["asked"]:
            r["the app, while asked"] = "over JARVIS" if over(h, a.j.h) else "under JARVIS"; r["under the app"] = free_of(a, h) if over(h, a.j.h) else []
            r["in the window, on top"] = a.page.js(f"(()=>{{const b={yes},q=b.getBoundingClientRect(),t=document.elementFromPoint(q.x+q.width/2,q.y+q.height/2);return [b.innerText,q.top>=0&&q.bottom<=innerHeight,b.contains(t)]}})()"); a.page.press(yes)
            r["answered"] = bool(a.page.until("document.body.innerText.includes('Deleted it.')", 8)); r["the app is back"] = bool(a.held(6)); a.shot(f"after-{size[2]}{more}")
        r["errors"] = [x for x in a.last() if "rror" in x]; out(f"asked {size[2]} {more}", **r); a.end()

def told(a, words, most=8): return wait(lambda: next((x for x in a.last() if x.startswith("APP") and words in x), None), most)
def spoken(a): return a.page.js("[...document.querySelectorAll('.nv-toast,.toast,#toast,[role=status]')].map(e=>e.innerText.trim()).filter(Boolean).join(' | ')")
def beside():
    for size in ((20, 10, 1310, 800), (10, 5, 1880, 1010), (20, 10, 1040, 700)):
        a = Whole(size=size, flags="least" if size[2] > 1100 else ""); r = {}; a.page.say("open test editor as a panel"); h = a.held(); time.sleep(.5); r["held"] = bool(h) and (a.fits(h), a.body(), free_of(a, h))
        if h and size[2] < 1100: a.page.press(SIZE); time.sleep(1.5); r["big"] = a.held(4) == h and (a.body(), free_of(a, h))
        a.shot(f"beside-{size[2]}"); a.page.say("delete the file please"); time.sleep(3.5); r["asked"] = over(h, a.j.h) if h else None, free_of(a, h) if h else None; a.shot(f"beside-asked-{size[2]}"); r["log"] = [] if h else a.last(); out(f"beside {size[2]}", **r); a.end()
def ends(all_=True):
    """Everything that can end while an app is held, through JARVIS as it really starts: the app, its words and its place."""
    for who, how in (("quit", "shown"), ("window", "shown"), ("service", "shown"), ("keeper", "shown"), ("everything", "covered"), ("everything", "shown"), ("reload", "shown"))[0 if all_ else 4:]:
        a = Whole(); b = App(); u.SetWindowTextW(P(b.h), "Test Editor"); type_in(b.h, "unsaved words "); time.sleep(.3); b.was = look(b.h); a.page.say("open test editor as a panel"); h = a.held(); r = {"held": h == b.h}
        if how == "covered": a.page.js("Nova.pullup.open('weather',{place:'Pune'})"); time.sleep(1.5); a.page.say("make the weather bigger"); time.sleep(1.5); r["covered"] = not over(h, a.j.h)
        keepers = [int(x) for x in subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-CimInstance Win32_Process | ? {{$_.CommandLine -like '*jcc.appkeep*{base.name}*'}} | % ProcessId"], capture_output=True, text=True).stdout.split()]; r["keepers"] = len(keepers)
        if who == "quit": u.PostMessageW(a.j.h, 0x0010, 0, 0); time.sleep(1); end(a.j.service)
        elif who == "window": end(a.j.p, True)
        elif who == "service": end(a.j.service)
        elif who == "reload": a.page.js("setTimeout(()=>location.reload(),50)"); time.sleep(3)
        else:
            k.OpenProcess.restype = P; k.TerminateProcess.argtypes = [P, w.UINT]
            both = [P(k.OpenProcess(1, False, one)) for one in ([a.j.service.pid] if who == "everything" else []) + keepers]
            for one in both: k.TerminateProcess(one, 1)         # (in the same instant: nobody is left to put anything back)
            if who == "everything": end(a.j.p, True)
        time.sleep(3); s = b.state(); r.update({"SAFE": s["SAFE"], "as it was": s["as it was"], "changed": s["changed"], "always on top": bool(look(b.h)["ex"] & 8)}); out(f"ends: {who}, {how}", **r)
        if who == "everything":
            a.end(); a = Whole(talk=False); time.sleep(2); s = b.state(); out("   at the next start", **{"as it was": s["as it was"], "changed": s["changed"], "note gone": not list((base/"state").rglob("app-panels*"))})
        b.end(); a.end()
def ends_all(): ends(False)
def cover():
    """What of JARVIS's can open over a panel; a panel that is dragged; two apps at once; a narrow window that scrolls."""
    a = Whole(); r = {}; one, two = App(), App(); u.SetWindowTextW(P(one.h), "Test Editor"); u.SetWindowTextW(P(two.h), "Paint"); one.was, two.was = look(one.h), look(two.h); a.page.say("open test editor as a panel"); h = a.held()
    for name, open_, shut in (("settings", "document.querySelector('[aria-label*=ettings]').click()", "[...document.querySelectorAll('dialog[open],[role=dialog]')].forEach(d=>[...d.querySelectorAll('button')].find(b=>b.innerText.trim()==='Close')?.click())"), ("a notice", "Nova.notify('A made-up notice that is long enough to need a second line, so that it reaches the app under it, as the longest ones do.')", "document.querySelector('.toast .nv-toast-x')?.click()"),
        ("Files", "document.querySelector('[aria-label*=iles]').click()", "document.querySelector('[aria-label*=iles]').click()")):
        a.page.js("void(" + open_ + ")"); time.sleep(1.3); r[name] = {"app": "over JARVIS" if over(h, a.j.h) else "under JARVIS", "under the app": free_of(a, h) if over(h, a.j.h) else []}; a.shot("cover-" + name.split()[-1]); a.page.js("void(" + shut + ")"); time.sleep(1.6); r[name]["back"] = bool(a.held(6))
        if not r[name]["back"]: a.page.say("open test editor as a panel"); a.held(8)
    x, y = json.loads(a.page.js("(()=>{const q=document.querySelector('.nv-pull.app .nv-pull-head').getBoundingClientRect();return JSON.stringify([q.x+q.width*.6,q.y+20])})()")); a.page.mouse("mousePressed", x, y); seen = []
    for i in range(12): a.page.mouse("mouseMoved", x + i*12, y + i*3); time.sleep(.03); seen.append(over(h, a.j.h))
    a.page.mouse("mouseReleased", x + 132, y + 33); r["dragged: over JARVIS while it moves"] = seen; r["and in its new place"] = bool(a.held(4)), a.body(); a.shot("dragged")
    a.page.say("open paint as a panel"); time.sleep(3.5); r["two at once"] = {"panels": a.page.js("Nova.apps.held().map(x=>x.app+' '+x.show).join(', ')"), "both over JARVIS": (over(one.h, a.j.h), over(two.h, a.j.h)), "controls": (free_of(a, one.h), free_of(a, two.h))}; a.shot("two-apps")
    a.page.say("make the paint bigger"); time.sleep(2); r["one made big"] = {"over": (over(one.h, a.j.h), over(two.h, a.j.h))}; a.shot("two-apps-big"); a.page.say("put the paint away"); time.sleep(2); r["one put away"] = {"over": (over(one.h, a.j.h), over(two.h, a.j.h)), "as it was": two.state()["as it was"]}
    a.page.say("give test editor back"); time.sleep(1.8); r["give it back, in words"] = over(one.h, a.j.h), one.state()["as it was"], a.page.js(f"!{BODY}")
    a.j.move(20, 10, 480, 640); time.sleep(.6); a.page.say("weather in Pune"); time.sleep(1.5); a.page.say("open test editor as a panel"); r["narrow, under the weather"] = bool(a.held(8)), free_of(a, one.h); a.shot("narrow"); a.page.js("void(document.querySelector('#nv-pullups').scrollTop=0)"); time.sleep(1); r["scrolled half away"] = "over JARVIS" if over(one.h, a.j.h) else "under JARVIS"
    a.j.move(20, 10, 460, 360); time.sleep(1.5); r["the smallest window"] = ("over JARVIS", free_of(a, one.h)) if over(one.h, a.j.h) else "under JARVIS"; a.shot("smallest"); r["errors"] = [x for x in a.last() if "rror" in x]
    out("cover", **r); one.end(); two.end(); a.end()
def dragged():
    """A panel dropped on JARVIS's buttons, and a long line of words in a small window: Stop and the rest can still be pressed."""
    KEYS = "JSON.stringify([...document.querySelectorAll('.nv-voice-keys button')].filter(b=>b.offsetWidth).map(b=>{const q=b.getBoundingClientRect(),t=document.elementFromPoint(q.x+q.width/2,q.y+q.height-4);return [b.innerText.trim(),b.contains(t)]}))"
    a = Whole(); b = App(); u.SetWindowTextW(P(b.h), "Test Editor"); b.was = look(b.h); a.page.say("open test editor as a panel"); a.held(); r = {}
    x, y = json.loads(a.page.js("(()=>{const q=document.querySelector('.nv-pull.app .nv-pull-head').getBoundingClientRect();return JSON.stringify([q.x+q.width*.6,q.y+20])})()")); a.page.mouse("mousePressed", x, y)
    for i in range(1, 13): a.page.mouse("mouseMoved", x, y + i*40); time.sleep(.03)
    a.page.mouse("mouseReleased", x, y + 480); time.sleep(.6); r["dropped on the buttons"] = bool(a.held(4)), free_of(a, b.h), json.loads(a.page.js(KEYS)); a.shot("dropped")
    a.j.move(20, 10, 480, 640); time.sleep(1); a.page.js("void(document.querySelector('#nv-captions .state').textContent='JARVIS cannot use the microphone. Allow it in Windows, then press Space. You can still type.')"); time.sleep(.4)
    r["long words at 480x640"] = json.loads(a.page.js(KEYS)), free_of(a, b.h); a.shot("long-words"); out("dragged", **r); b.end(); a.end()
def button_():
    """The button "Make it bigger" where even the big panel has too little room: the app is given back with the reason."""
    a = Whole(flags="least", size=(10, 5, 1880, 1010)); r = {}; a.page.say("open test editor as a panel"); r["held, big"] = bool(a.held()); a.page.press(SIZE); time.sleep(1.4)
    a.j.move(20, 10, 960, 620); time.sleep(1.2); r["says"] = a.page.js(f"{BODY}?.innerText"); a.page.js("void(document.querySelector('.nv-pull.app .nv-pull-body button')?.click())"); r["pressed"] = told(a, "gone", 6), bool(a.page.until(f"!{BODY}", 4)); out("button", **r); a.end()
def scaled():
    """JARVIS's page at other scales, all of it joined."""
    for s in ("1.25", "1.5", "2"):
        a = Whole(size=(10, 5, 1880, 1010), args=("--force-device-scale-factor=" + s,)); r = {"scale": a.page.js("devicePixelRatio")}; a.page.say("open test editor as a panel"); h = a.held(); r["held in the body"] = bool(h) and a.fits(h); r["under it"] = h and free_of(a, h)
        a.page.press(SIZE); time.sleep(1.2); h = a.held(6); r["bigger"] = bool(h) and a.fits(h), h and free_of(a, h); a.shot("scale-" + s); a.page.say("put it away"); time.sleep(1.5); r["put away"] = bool(a.page.js(f"!{BODY}")); out("scaled", **r); a.end()
def browser():
    """A real program: Chrome and Edge, each with a profile of its own that is made for this and a made-up page."""
    for name, exe in (("Google Chrome", "chrome.exe"), ("Microsoft Edge", "msedge.exe")):
        a = Whole(); r = {}; shown_ = lambda: a.page.js("(Nova.apps.held()[0]||{}).show===true"); app = lambda: next((h for h in tops() if "Made-up page" in title(h)), None); t = time.time()
        held = lambda most=20: bool(wait(lambda: shown_() and app() and over(app(), a.j.h) and a.fits(app()), most))
        a.page.say(f"open {name.lower()} as a panel"); r["held"] = held(), round(time.time() - t, 1); h = app()
        if not h: out("browser " + name, **r, log=a.last(), titles=[title(x) for x in tops()]); a.end(); continue
        note = next((base/"state").rglob("app-panels*")); was = json.loads(note.read_text("utf-8"))[0]; page = Page("bridge_app.mjs", port + 300); words_ = "document.querySelector('textarea').value"
        page.js("document.querySelector('textarea').focus()"); page.ask(do="type", c="unsaved words"); r["typed in the page"] = page.js(words_); r["page fits"] = page.js("innerWidth+'x'+innerHeight"), a.body(); r["under it"] = free_of(a, h); shot_(a, h, name + "-held")
        a.page.say("make it bigger"); time.sleep(1.5); r["bigger"] = held(6), a.body(), page.js("innerWidth+'x'+innerHeight"), free_of(a, h); r["painted"] = painted(h); shot_(a, h, name + "-big")
        a.page.say("put it away"); time.sleep(1.8); r["put away"] = {"still open": bool(u.IsWindow(h)), "under JARVIS": not over(h, a.j.h), "at": rect(h), "text": page.js(words_)}
        a.page.say("bring it back"); r["brought back"] = held(), app() == h, page.js(words_); time.sleep(1.2); shot_(a, h, name + "-back"); a.page.js("void(document.querySelector('[aria-label*=ettings]').click())"); time.sleep(2.5); r["under Settings"] = not over(h, a.j.h)
        a.page.js("[...document.querySelectorAll('dialog[open],[role=dialog]')].forEach(d=>[...d.querySelectorAll('button')].find(b=>b.innerText.trim()==='Close')?.click())"); time.sleep(.3); page.js("document.body.style.background='#fff';document.querySelector('h1').textContent='Changed while covered'"); r["after Settings"] = held(6); time.sleep(1.2); r["painted then"] = painted(h); shot_(a, h, name + "-after"); started = sum(x.startswith("OPENED") for x in a.last()); r["started"] = started
        keepers = [int(x) for x in subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-CimInstance Win32_Process | ? {{$_.CommandLine -like '*jcc.appkeep*{base.name}*'}} | % ProcessId"], capture_output=True, text=True).stdout.split()]
        k.OpenProcess.restype = P; k.TerminateProcess.argtypes = [P, w.UINT]
        for one in [P(k.OpenProcess(1, False, x)) for x in [a.j.service.pid] + keepers]: k.TerminateProcess(one, 1)
        end(a.j.p, True); time.sleep(2); r["JARVIS ended"] = {"window there": bool(u.IsWindow(h)) and bool(u.IsWindowVisible(h)) and on_screen(rect(h)), "text": page.js(words_), "at": rect(h), "always on top": bool(look(h)["ex"] & 8)}
        a.end(); a = Whole(talk=False); time.sleep(2); r["JARVIS started again"] = {"at": rect(h), "text": page.js(words_), "note gone": not list((base/"state").rglob("app-panels*"))}
        a.page.js("void Nova.setVoice(true)"); time.sleep(1); a.page.say(f"open {name.lower()} as a panel"); r["held again"] = held(), app() == h, page.js(words_); u.PostMessageW(h, 0x0010, 0, 0); time.sleep(2.5); r["closed with its own X"] = not u.IsWindow(h) or [title(x) for x in tops()], bool(a.page.until(f"!{BODY}", 5))
        out("browser " + name, **r); page.end()
        if u.IsWindow(h): subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid(h))], capture_output=True)
        a.end()
def painted(h):
    """How much of a window's page is really drawn after it changed size: the share of its lower right quarter that is the page's white."""
    from PIL import Image
    g = ctypes.WinDLL("gdi32"); g.CreateCompatibleDC.restype = g.CreateCompatibleBitmap.restype = u.GetWindowDC.restype = P; r = rect(h); W, H = r[2]-r[0], r[3]-r[1]; dc = P(u.GetWindowDC(P(h))); m = P(g.CreateCompatibleDC(dc)); b = P(g.CreateCompatibleBitmap(dc, W, H)); g.SelectObject(m, b); u.PrintWindow(P(h), m, 2)
    head = (ctypes.c_char*40).from_buffer_copy(struct.pack("<IiiHHIIiiII", 40, W, -H, 1, 32, 0, 0, 0, 0, 0, 0)); data = ctypes.create_string_buffer(W*H*4); g.GetDIBits(m, b, 0, H, data, head, 0); q = Image.frombuffer("RGB", (W, H), data.raw, "raw", "BGRX", 0, 1).crop((W//2, H//2, W-30, H-30)).convert("L"); g.DeleteObject(b); g.DeleteDC(m)
    return round(sum(q.histogram()[240:]) / (q.width*q.height), 2)
def paint():
    """Chrome alone on this desktop, with no JARVIS near it: does it draw its page again when its window is made larger? And with its own "am I covered?" switched off?"""
    for more in ([], ["--disable-features=CalculateNativeWinOcclusion"]):
        page = base/"page.html"; page.write_text("<!doctype html><title>Made-up page</title><h1>Made-up page</h1>", "utf-8"); before = set(tops())
        p = run(r"C:\Program Files\Google\Chrome\Application\chrome.exe", f"--user-data-dir={base/('profile-'+str(time.time_ns()))}", "--no-first-run", "--no-default-browser-check", "--disable-sync", "--window-position=140,60", "--window-size=700,400", *more, page.as_uri())
        h = wait(lambda: next((x for x in tops() if x not in before and "Made-up page" in title(x)), None), 20); time.sleep(2); a = painted(h); u.SetWindowPos(P(h), None, 140, 60, 1100, 760, 0x14); time.sleep(2.5); out("paint, alone", flags=more, before=a, larger=painted(h)); subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid(h))], capture_output=True); time.sleep(1)
def shot_(a, h, name):
    global title; real = title; title = lambda x: "Paint" if x == h else real(x)
    try: a.shot(name.replace(" ", "-"))
    finally: title = real
def history():
    """What the chat says when an app could not be held."""
    a = Whole(talk=False); r = {}; said = "[...document.querySelectorAll('.nv-steps li,#messages .msg,[data-rid]')].map(e=>e.innerText.trim()).filter(Boolean).join(' | ')"
    a.page.say("open never comes as a panel"); time.sleep(3); r["at first"] = "Opening Never Comes" in a.page.js("document.body.innerText"); told(a, "gone", 20); time.sleep(1.5); r["in Talk"] = a.page.js("document.body.innerText").count("Opening Never Comes")
    a.page.js("void Nova.setVoice(false)"); time.sleep(2.5); text = a.page.js("document.body.innerText"); r["in the chat"] = {"why": "could not find the window of Never Comes in time" in text, "Opened": "Opened Never Comes" in text, "still says Opening": "Opening Never Comes" in text}; a.shot("history"); out("history", **r); a.end()
def live_():
    """Live mode while apps are held: what the AI is told, and where the sign is."""
    a = Whole(args=()); r = {}; app = lambda: next((h for h in tops() if "Google Chrome" in title(h)), None)
    a.page.say("live mode on"); time.sleep(2); a.page.say("open google chrome as a panel"); h = wait(lambda: a.page.js("(Nova.apps.held()[0]||{}).show===true") and app(), 20); time.sleep(1.5); page = Page("bridge_app.mjs", port + 300)
    # (No window is ever "in use" on a desktop that is not shown, so the word Windows sends when one becomes it is sent by hand.)
    front = lambda x: (u.SetWindowPos(P(x), P(-1), 0, 0, 0, 0, 0x13), u.SetWindowPos(P(x), P(-2), 0, 0, 0, 0, 0x13), u.NotifyWinEvent(3, P(x), 0, 0), time.sleep(1.8), {a.j.h: "JARVIS", h: "Chrome"}.get(x, "the editor"))[4]
    def asked(words):
        a.page.say(words); time.sleep(3.5); got = [json.loads(x[6:]) for x in a.news().splitlines() if x.startswith("ASKED ")][-1]; at = got.find("(Live view"); return got[got.find("included: read_window gives that. ") + 34:][:700] if at >= 0 else "NOTHING"
    signs = lambda: [x for x in every() if pid(x) == a.j.service.pid and u.IsWindowVisible(x) and rect(x)[2] - rect(x)[0] > 100]
    r["JARVIS in front"] = front(a.j.h), asked("press the save draft button and then fill in the form")
    r["the app in front"] = front(h), asked("fill in the box there")
    for name, size in (("usual", None), ("whole screen", (0, 0, u.GetSystemMetrics(0), u.GetSystemMetrics(1) - 48)), ("small, at the top", (420, 0, 1040, 700))):
        if size: a.j.move(*size); time.sleep(1.5)
        if name == "whole screen": a.page.say("make it bigger"); time.sleep(1.5)
        all_, sg = every(), signs(); x = rect(sg[0]) if sg else None; b = rect(h); d = a.page.js("devicePixelRatio")
        r["sign, " + name] = {"signs": len(sg), "at": x, "over the app": bool(sg) and all_.index(sg[0]) < all_.index(h), "app at": b, "touches the app": bool(x) and x[0] < b[2] and b[0] < x[2] and x[1] < b[3] and b[1] < x[3], "over JARVIS's": free_of_box(a, x) if x else None, "clicks go through": bool(x) and bool(look(sg[0])["ex"] & 0x20)}
        if name == "whole screen": a.page.say("press save draft"); time.sleep(2.5); r["press save draft, no AI"] = page.js("document.querySelector('textarea').value"), sum("press save draft" in x for x in a.news().splitlines() if x.startswith("ASKED"))
        shot_(a, h, "live-" + name.split(",")[0].replace(" ", "-"))
    a.j.move(20, 10, 1280, 800); time.sleep(1); a.page.say("make it smaller"); time.sleep(1.5); a.page.say("open test editor as a panel"); time.sleep(4); e = a.editor()
    r["both held"] = a.page.js("Nova.apps.held().map(x=>x.app+' '+x.show).join(', ')")
    front(h); front(a.j.h); r["two apps, Chrome used last"] = asked("what does this window say in the box")[:200]; front(e); front(a.j.h); r["two apps, the editor used last"] = asked("click the box here")[:200]
    a.page.say("put the test editor away"); time.sleep(2); front(h); page.js("document.title='Online banking - Sign in'"); time.sleep(2); r["a private page"] = asked("click the first button there")[:300]; page.js("document.title='Made-up page'"); time.sleep(5); front(a.j.h)
    a.page.say("live mode off"); time.sleep(1.5); r["sign after off"] = len(signs()); r["asked after off"] = asked("press the save draft button please"); out("live", **r); page.end(); subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid(h))], capture_output=True); a.end()
def others():
    """JARVIS's own camera panel and the answer card, alone and with an app held."""
    a = Whole(); r = {}; cam = "!!document.querySelector('video')&&document.querySelector('video').videoWidth>0&&document.querySelector('video').checkVisibility()"; card = "[...document.querySelectorAll('[class*=nv-card],[class*=answer]')].some(e=>e.checkVisibility()&&/About 31.4|All 8 questions/.test(e.innerText))"
    a.page.say("open the camera"); r["camera"] = bool(a.page.until(cam, 10)); time.sleep(1); a.shot("camera"); a.page.say("open test editor as a panel"); h = a.held(); time.sleep(1.5); r["with an app"] = {"app": bool(h), "camera": a.page.js(cam), "under the app": free_of(a, h) if h else None}; a.shot("camera-app")
    a.page.say("close the camera"); time.sleep(2); r["camera closed"] = not a.page.js(cam); a.page.say("do my homework"); r["answer card"] = bool(a.page.until(card, 12)); time.sleep(1.5); h = a.editor(); r["card and app"] = {"app over JARVIS": over(h, a.j.h), "under the app": free_of(a, h) if over(h, a.j.h) else []}; a.shot("card-app"); out("others", **r, log=a.last()[-4:]); a.end()
def last_used():
    """Two apps held: the one used last lies on top again when JARVIS is clicked, so it is also the one live mode reads."""
    a = Whole(); r = {}; one, two = App(), App(); u.SetWindowTextW(P(one.h), "Test Editor"); u.SetWindowTextW(P(two.h), "Paint"); one.was, two.was = look(one.h), look(two.h)
    a.page.say("open test editor as a panel"); a.held(); a.page.say("open paint as a panel"); time.sleep(4); r["both"] = a.page.js("Nova.apps.held().map(x=>x.app+' '+x.show).join(', ')"); names = {one.h: "editor", two.h: "paint", a.j.h: "JARVIS"}
    raise_ = lambda x: (u.SetWindowPos(P(x), P(-1), 0, 0, 0, 0, 0x13), u.SetWindowPos(P(x), P(-2), 0, 0, 0, 0, 0x13), u.NotifyWinEvent(3, P(x), 0, 0), time.sleep(1.2))
    for who, h in (("editor", one.h), ("paint", two.h), ("editor again", one.h)): raise_(h); raise_(a.j.h); r["after using the " + who] = [names[x] for x in every() if x in names]
    out("last_used", **r); a.end(); one.end(); two.end()
def looks():
    """Chrome held while JARVIS is changed to its owner's liking: theme, colour, text, spacing and hologram, in words and in one go."""
    a = Whole(); r = {}; app = lambda: next((h for h in tops() if "Made-up page" in title(h)), None)
    held = lambda most=20: bool(wait(lambda: a.page.js("(Nova.apps.held()[0]||{}).show===true") and app() and over(app(), a.j.h) and a.fits(app()), most))
    see = lambda name: (time.sleep(2.5), r.update({name: {"right": held(6), "body": a.body(), "under the app": free_of(a, app()), "painted": painted(app()), "look": a.page.js("[document.documentElement.className,getComputedStyle(document.body).fontSize,NovaCore.id].join(' | ')")}}), shot_(a, app(), "look-" + name))
    a.page.say("open google chrome as a panel"); r["held"] = held(); see("standard")
    for words_ in ("make the text bigger", "switch to the light theme", "make it gold"): a.page.say(words_); time.sleep(1.5)
    see("in words")
    for name, values, idea in (("light", dict(theme="light", colour="coral", text="largest", spacing="roomy"), "leviathan"), ("dark", dict(theme="dark", colour="violet", text="smaller", spacing="compact"), "mercury")):
        r[name + " set"] = a.page.js(f"api('/api/customise',{{action:'set',values:{json.dumps(dict(values, hologram=idea))}}}).then(d=>d.said||'set').catch(e=>'NO '+e)"); a.page.js("void setTimeout(()=>location.reload(),50)"); time.sleep(4); a.page.js("void Nova.setVoice(true)"); time.sleep(1.5)
        if not held(3): a.page.say("open google chrome as a panel"); held()
        see(name); a.page.say("make the text " + ("bigger" if name == "dark" else "smaller")); time.sleep(1); r[name + " with the line that says so"] = free_of(a, app()) if over(app(), a.j.h) else "under JARVIS"; a.page.press(SIZE); time.sleep(1.5); see(name + "-big"); a.page.say("delete the file please"); yes = "[...document.querySelectorAll('button')].find(b=>/^(Yes|Allow|Approve|Do it|Delete)/i.test(b.innerText.trim())&&b.checkVisibility()&&b.offsetWidth)"
        r[name + " asked"] = bool(a.page.until(f"!!({yes})", 8)); time.sleep(1.2); shot_(a, app(), "look-" + name + "-asked"); r[name + " while asked"] = ["over", free_of(a, app())] if over(app(), a.j.h) else "under JARVIS"; a.page.press(yes); r[name + " back"] = held(8)
    out("looks", **r, log=a.last()[-6:]); h = app()
    if h: subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid(h))], capture_output=True)
    a.end()
def every():
    found = []; h = u.GetTopWindow(None)
    while h: found.append(h); h = u.GetWindow(P(h), 2)
    return found
def free_of_box(a, box):
    was, keep_ = globals()["seen_at"], box; globals()["seen_at"] = lambda _h: list(box)
    try: return free_of(a, 0)
    finally: globals()["seen_at"] = was
def css():
    a = Whole(size=(20, 10, 1310, 800)); a.page.say("open test editor as a panel"); a.held(); a.page.press(SIZE); time.sleep(1.5)
    print(a.page.js("JSON.stringify([document.body.className,...['.composer-wrap','#nv-captions','main.center','.composer'].map(q=>{const e=document.querySelector(q),c=getComputedStyle(e),r=e.getBoundingClientRect();return [q,c.position,c.display,c.width,c.alignSelf,c.marginLeft,c.maxWidth,Math.round(r.x),Math.round(r.y),Math.round(r.height)]})])")); a.end()
def kinds():
    """What apps do of themselves."""
    a = Whole(flags="least", size=(20, 10, 960, 620)); r = {}; a.page.say("open test editor as a panel"); r["no room at 960x620"] = told(a, "gone", 14); time.sleep(.6); h = a.editor(); r["it is open by itself"] = over(h, a.j.h), "BROUGHT UP" in a.news(); r["said"] = spoken(a); a.shot("least-given"); u.PostMessageW(h, 0x8005, 0, 0); time.sleep(.5)
    a.j.move(10, 5, 1880, 1010); time.sleep(.8); a.page.say("open test editor as a panel"); h = a.held(); time.sleep(.4); r["with room: grows for it"] = bool(h) and (a.fits(h), a.page.js(f"{BODY}.closest('.nv-pull').className")); a.shot("least-big")
    a.page.press(SIZE); time.sleep(1.6); r["made smaller"] = {"over JARVIS": over(h, a.j.h), "says": a.page.js(f"{BODY}.innerText")}; a.shot("least-small"); a.page.press("document.querySelector('.nv-pull.app .nv-pull-body button')"); r["its button: seen again"] = bool(a.held(6)); out("kinds: needs much room", **r); a.end()
    a = Whole(flags="ask"); r = {}; a.page.say("open test editor as a panel"); h = a.held(); type_in(h, "unsaved words "); time.sleep(.2)
    u.PostMessageW(h, 0x0010, 0, 0); d = wait(lambda: next((x for x in tops() if cls(x) == "#32770"), None), 4); time.sleep(.5); r["its question"] = over(d, h), over(h, a.j.h); a.shot("save"); button(d, 2); time.sleep(.4)
    a.page.say("weather in Pune"); a.page.until("document.querySelectorAll('.nv-pull.in').length===2", 6); time.sleep(1.6); r["with another panel"] = bool(a.held(4)), free_of(a, h); a.shot("two")
    a.page.say("make the weather bigger"); time.sleep(1.8); r["the other one big: app under JARVIS"] = not over(h, a.j.h); a.shot("other-big"); u.PostMessageW(h, 0x0010, 0, 0); d = wait(lambda: next((x for x in tops() if cls(x) == "#32770"), None), 4)
    r["its question then: brought up"] = bool(wait(lambda: over(d, a.j.h) and over(h, a.j.h), 5)); time.sleep(.6); a.shot("asks"); button(d, 6); r["Yes: closed, panel gone"] = told(a, "gone", 5), bool(a.page.until(f"!{BODY}", 4)), not u.IsWindow(h); out("kinds: its question", **r); a.end()
    a = Whole(); r = {}; t = time.time(); a.page.say("open never comes as a panel"); r["no window"] = told(a, "gone", 20), round(time.time() - t, 1); time.sleep(.5); r["said"] = spoken(a); r["panel gone"] = a.page.js(f"!{BODY}")
    b = App(); u.SetWindowTextW(P(b.h), "Test Editor"); type_in(b.h, "unsaved words "); b.was = look(b.h); a.page.say("pull up test editor"); h = a.held(); r["one that was open is taken"] = h == b.h, "OPENED Test Editor" not in a.news()
    a.page.js("Nova.setMode?.('chat')||void Nova.setVoice(false)"); time.sleep(1.5); s = b.state(); r["Talk left: given back"] = s["as it was"], s["changed"], not over(b.h, a.j.h)
    a.page.say("open test editor as a panel"); h = a.held(); r["asked for in Chat: Talk opens with it"] = bool(h), a.page.js("document.body.classList.contains('nv-voice')")
    if h: u.ShowWindowAsync(h, 6); r["its Minimise"] = told(a, "gone", 4) and bool(a.page.until(f"!{BODY}", 4)), bool(u.IsIconic(h))
    out("kinds: others", **r); b.end(); a.end()

def watch(a, seconds, h=None):
    """Every moment for a while: is the app over JARVIS, and how far is it from its panel's body then? In pixels, and how long it was wrong."""
    t0, rows = time.time(), []
    while time.time() - t0 < seconds:
        h = h or a.editor()
        if not h: time.sleep(.02); continue
        up = over(h, a.j.h) and not u.IsIconic(h); one = a.page.js(f"!!{BODY}") and a.body()
        off = max(abs(x - y) for x, y in zip(seen_at(h), keep.frame_at(a.j, one))) if one else 999
        rows.append((round(time.time() - t0, 2), up, off))
    bad = [(t, off) for t, up, off in rows if up and off > 2]
    turns = [rows[i][:2] for i in range(1, len(rows)) if rows[i][1] != rows[i-1][1]]
    return {"looks": len(rows), "over JARVIS in the wrong place": bad[:4] + bad[-8:], "over/under turns": turns}

def moving():
    a = Whole(); r = {}; a.page.say("open test editor as a panel"); r["opening"] = watch(a, 4); h = a.held()
    a.page.press(SIZE); r["growing"] = watch(a, 2.5, h); a.page.press(SIZE); r["shrinking"] = watch(a, 2.5, h)
    out("moving", **r); a.end()

if __name__ == "__main__":
    try:
        for item in sys.argv[4:]:
            try: globals()[item]()
            except Exception as e:
                import traceback; at = e.__traceback__.tb_next; print("SO FAR", at and at.tb_frame.f_locals.get("r")); traceback.print_exc(); print("BENCH ERROR", item, repr(e), flush=True)
    finally:
        for p in mine.values():
            if alive(p): end(p, True)
