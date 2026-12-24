"""JARVIS's own window really opens: the program itself, started against a service of its own with throwaway data, on a
Windows desktop nobody sees. Skipped where the program has not been made (installer/desktop_runtime.py)."""
import ctypes
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

from jcc import policy

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "runtime" / "desktop" / "JARVIS.exe"


@unittest.skipUnless(os.name == "nt" and PROGRAM.is_file(), "needs JARVIS's window program on Windows")
class TestTheWindow(unittest.TestCase):
    def test_it_opens(self):
        from ctypes import wintypes as w
        kernel, user = ctypes.WinDLL("kernel32", use_last_error=True), ctypes.WinDLL("user32", use_last_error=True)

        class Start(ctypes.Structure):
            _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desk", w.LPWSTR), ("title", w.LPWSTR), *((n, w.DWORD) for n in ("x", "y", "xs", "ys", "xc", "yc", "fill", "flags")),
                        ("show", w.WORD), ("cb2", w.WORD), ("r2", ctypes.c_void_p), ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE)]

        class Made(ctypes.Structure):
            _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]

        each = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        user.CreateDesktopW.restype = w.HANDLE
        user.CreateDesktopW.argtypes = [w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
        user.EnumDesktopWindows.argtypes = [w.HANDLE, each, w.LPARAM]
        user.CloseDesktop.argtypes = kernel.CloseHandle.argtypes = [w.HANDLE]
        kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        base = Path(tempfile.mkdtemp(prefix="jarvis-window-"))
        self.addCleanup(shutil.rmtree, base, ignore_errors=True)
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("JCC_")}, "JCC_STATE_DIR": str(base / "state"), "JCC_VAULT": str(base / "vault"),
               "JCC_JOBS_ROOT": str(base / "jobs"), "JCC_PROJECTS_ROOT": str(base / "projects"),
               **{name: "1" for name in ("JCC_NO_CREDMAN", "JCC_NO_LOCAL_CONFIG", "JCC_NO_DUCKING", "JCC_NO_DECIDER", "JCC_NO_WINDOW_FIND")}}

        name = f"jarvistest{os.getpid()}"
        desk = user.CreateDesktopW(name, None, None, 0, 0x10000000, None)
        self.assertTrue(desk, "no desktop to open it on")
        self.addCleanup(user.CloseDesktop, desk)
        block = ctypes.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in env.items()) + "\0\0")

        def end(pid: int) -> None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)

        def run(*command) -> int:
            """Started on that desktop, and so is all that it starts."""
            start, made = Start(cb=ctypes.sizeof(Start), desk=f"WinSta0\\{name}"), Made()
            self.assertTrue(kernel.CreateProcessW(None, ctypes.create_unicode_buffer(subprocess.list2cmdline(command)), None, None, False, 0x08000400, block, str(ROOT),
                                                  ctypes.byref(start), ctypes.byref(made)), ctypes.get_last_error())
            for handle in (made.process, made.thread):
                self.addCleanup(kernel.CloseHandle, handle)
            self.addCleanup(kernel.WaitForSingleObject, made.process, 10000)
            self.addCleanup(end, made.pid)
            return made.pid

        service = run(sys.executable, "-m", "jcc", "gui", "--no-browser", "--port", str(port))
        until = time.time() + 60
        while True:
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5).close()
                break
            except OSError:
                self.assertLess(time.time(), until, "the test's own service did not start")
                time.sleep(0.3)

        # (Both always given: without them the program opens the data of the JARVIS its owner uses.)
        run(str(PROGRAM), f"--jarvis-state={base / 'state'}", f"--jarvis-port={port}")
        self.addCleanup(end, service)              # (first of all: it would start the window again)

        def shown() -> list[tuple[str, int]]:
            found = []

            def look(handle, _):
                text, box = ctypes.create_unicode_buffer(300), w.RECT()
                user.GetWindowTextW(handle, text, 300)
                user.GetWindowRect(handle, ctypes.byref(box))
                if user.IsWindowVisible(handle) and text.value:
                    found.append((text.value, box.right - box.left))
                return True
            user.EnumDesktopWindows(desk, each(look), 0)
            return found

        until, seen = time.time() + 60, []
        while time.time() < until and not any(policy.MAIN_WINDOW.search(title) and width > 400 for title, width in seen):
            time.sleep(0.5)
            seen = shown()
            self.assertFalse([title for title, _ in seen if title == "Error"], "the window program stopped with an error")
        self.assertTrue(any(policy.MAIN_WINDOW.search(title) and width > 400 for title, width in seen), f"it did not open; what is shown: {seen}")


if __name__ == "__main__":
    unittest.main()
