"""Trial only. Windows does not let a program change the windows of one with more rights. An administrator app is that case, but starting one puts a
prompt on the screen, so the same rule is tried one step lower: the test editor runs as usual, and this program starts itself again with FEWER rights
(low integrity) and tries what hold.py does. Nothing is raised and nothing is got round.   python rights.py <editor.exe> <folder>"""
import ctypes, json, os, subprocess, sys, time
from ctypes import wintypes as w
from hold import u, k, P, look, rect, dwm
adv = ctypes.WinDLL("advapi32", use_last_error=True)
class SI(ctypes.Structure): _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desk", w.LPWSTR), ("title", w.LPWSTR), ("a", w.DWORD*8), ("sw", w.WORD), ("r2", w.WORD), ("b", P), ("h", w.HANDLE*3)]
class PI(ctypes.Structure): _fields_ = [("p", w.HANDLE), ("t", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]
class SA(ctypes.Structure): _fields_ = [("n", w.DWORD), ("sd", P), ("inherit", w.BOOL)]
def tried(f): ctypes.set_last_error(0); got = f(); return [got if isinstance(got, (int, str)) or got is None else str(got), ctypes.get_last_error()]

if sys.argv[1] == "inside":
    h, handle = int(sys.argv[2]), int(sys.argv[3]); out = {}
    before = rect(h); out["its place can be read"] = before[2] > before[0]
    out["move"] = tried(lambda: u.SetWindowPos(h, None, 10, 20, 500, 300, 0x4014)); time.sleep(.4); out["moved"] = rect(h) != before
    out["minimise"] = tried(lambda: u.ShowWindowAsync(h, 7)); time.sleep(.4); out["minimised"] = bool(u.IsIconic(h))
    out["style"] = tried(lambda: u.SetWindowLongPtrW(h, -16, u.GetWindowLongPtrW(h, -16) & ~0xC00000)); out["owner"] = tried(lambda: u.SetWindowLongPtrW(h, -8, handle)); out["parent"] = tried(lambda: u.SetParent(h, handle))
    out["key"] = tried(lambda: u.PostMessageW(h, 0x0102, 65, 0)); print(json.dumps(out)); sys.exit()

editor, folder = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); os.makedirs(folder, exist_ok=True)
sd = P(); adv.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [w.LPCWSTR, w.DWORD, P, P]; assert adv.ConvertStringSecurityDescriptorToSecurityDescriptorW("D:(A;;GA;;;WD)S:(ML;;NW;;;LW)", 1, ctypes.byref(sd), None)   # (my own desktop: programs with fewer rights may use it)
sa = SA(ctypes.sizeof(SA), sd, False); name = f"ar{os.getpid()}"; u.CreateDesktopW.restype = P; desk = u.CreateDesktopW(name, None, None, 0, 0x10000000, ctypes.byref(sa)); assert desk and u.SetThreadDesktop(desk)
def run(command, token=None, out=None):
    s, p = SI(), PI(); s.cb = ctypes.sizeof(s); s.desk = "winsta0\\" + name; cmd = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
    if out is not None: s.a[7] = 0x100; s.h[1] = s.h[2] = out
    ok = adv.CreateProcessAsUserW(token, None, cmd, None, None, out is not None, 0x08000000, None, None, ctypes.byref(s), ctypes.byref(p)) if token else k.CreateProcessW(None, cmd, None, None, False, 0x08000000, None, None, ctypes.byref(s), ctypes.byref(p)); assert ok, ctypes.get_last_error(); return p
log = os.path.join(folder, "rights.log"); open(log, "w").close(); app = run([editor, "Editor rights", log, "-"]); kind = ctypes.WINFUNCTYPE(w.BOOL, P, P); u.EnumDesktopWindows.argtypes = [P, kind, P]
def find():
    got = []; p = w.DWORD(); u.EnumDesktopWindows(desk, kind(lambda h, _: (u.GetWindowThreadProcessId(h, ctypes.byref(p)), got.append(h) if p.value == app.pid and u.IsWindowVisible(h) else None) and True), None); return got
for _ in range(60):
    if find(): break
    time.sleep(.1)
time.sleep(.5); h = find()[0]; was = look(h); mine = u.CreateWindowExW; mine.restype = P; mine.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int]*4 + [P]*4; host = mine(0, "STATIC", "host", 0x10CF0000, 0, 0, 900, 600, None, None, None, None)
def lowered():
    t, d = w.HANDLE(), w.HANDLE(); k.GetCurrentProcess.restype = P; adv.OpenProcessToken.argtypes = [P, w.DWORD, P]; assert adv.OpenProcessToken(k.GetCurrentProcess(), 0x00B, ctypes.byref(t)) or True
    adv.OpenProcessToken(k.GetCurrentProcess(), 0xF01FF, ctypes.byref(t)); adv.DuplicateTokenEx.argtypes = [P, w.DWORD, P, ctypes.c_int, ctypes.c_int, P]; assert adv.DuplicateTokenEx(t, 0x02000000, None, 2, 1, ctypes.byref(d)), ctypes.get_last_error()
    sid = P(); adv.ConvertStringSidToSidW.argtypes = [w.LPCWSTR, P]; adv.ConvertStringSidToSidW("S-1-16-4096", ctypes.byref(sid))
    class Label(ctypes.Structure): _fields_ = [("sid", P), ("attributes", w.DWORD)]
    label = Label(sid, 0x20); adv.SetTokenInformation.argtypes = [P, ctypes.c_int, P, w.DWORD]; assert adv.SetTokenInformation(d, 25, ctypes.byref(label), ctypes.sizeof(label) + 12), ctypes.get_last_error(); return d
adv.CreateProcessAsUserW.argtypes = [P, w.LPCWSTR, P, P, P, w.BOOL, w.DWORD, P, w.LPCWSTR, P, P]
import msvcrt
for who, token in (("the same rights", None), ("fewer rights", lowered())):
    path = os.path.join(folder, "rights-" + who.replace(" ", "-") + ".txt"); f = open(path, "w"); os.set_handle_inheritable(msvcrt.get_osfhandle(f.fileno()), True); command = [sys.executable, "-B", os.path.abspath(__file__), "inside", str(h), str(host)]
    if token is None: token = w.HANDLE(); adv.OpenProcessToken(k.GetCurrentProcess(), 0xF01FF, ctypes.byref(token))
    order = who; p = run(command, token, msvcrt.get_osfhandle(f.fileno())); m = w.MSG(); t = time.time()
    while time.time() - t < 6:
        while u.PeekMessageW(ctypes.byref(m), None, 0, 0, 1): u.DispatchMessageW(ctypes.byref(m))
        time.sleep(.02)
    f.close(); print("RIGHTS", who, "|", open(path).read().strip()[-900:], flush=True)
    subprocess.run(["taskkill", "/F", "/PID", str(app.pid)], capture_output=True)
    if who == "the same rights":
        app = run([editor, "Editor rights 2", log, "-"]); time.sleep(1.5); h = find()[0]
