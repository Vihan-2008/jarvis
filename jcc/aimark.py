"""Which programs an AI started: they are never given JARVIS's window.

The window's page carries the key that lets it press every button of JARVIS. A command of an AI runs under the same
account as its owner, so the account alone does not tell them apart. Every program JARVIS starts for an AI is therefore
marked, and whatever that program starts carries the mark on: on Windows a named job object, elsewhere a word in its
surroundings. It is looked for in the caller and in everything that started it.

This keeps an AI that was talked into something away from the window. It cannot stop a program made to shed the mark.
Where the mark cannot be read, the caller counts as the owner's own, so that nobody is locked out of JARVIS.
"""
from __future__ import annotations

import os
import subprocess
import sys

WORD = "JCC_STARTED_BY_AI"
JOB = "Local\\jarvis-command-started-by-ai"
_job = None
_outside: dict[int, int] = {}               # programs this one started for an AI that Windows would not mark, and when each was started


def surroundings(env: dict | None = None) -> dict:
    """The surroundings for a program that works for an AI: those given (or this program's own), with the mark."""
    return {**(os.environ if env is None else env), WORD: "1"}


def _kernel():
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes, kernel.CreateJobObjectW.restype = (ctypes.c_void_p, wintypes.LPCWSTR), wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes, kernel.SetInformationJobObject.restype = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD), wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes, kernel.AssignProcessToJobObject.restype = (wintypes.HANDLE, wintypes.HANDLE), wintypes.BOOL
    kernel.GetProcessId.argtypes, kernel.GetProcessId.restype = (wintypes.HANDLE,), wintypes.DWORD
    kernel.IsProcessInJob.argtypes, kernel.IsProcessInJob.restype = (wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)), wintypes.BOOL
    kernel.OpenProcess.argtypes, kernel.OpenProcess.restype = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD), wintypes.HANDLE
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    return kernel


def _the_job(kernel):
    """The job object with this name, made by whichever part of JARVIS asks first. It limits nothing: it is only a mark.
    Windows has to be told so for one thing, or ordinary programs that start a helper outside their own job (some
    installers and updaters do) would be refused it. Such a helper loses the mark; every other one keeps it."""
    global _job
    if not _job:
        import ctypes
        _job = kernel.CreateJobObjectW(None, JOB)
        limits = (ctypes.c_byte * (144 if ctypes.sizeof(ctypes.c_void_p) == 8 else 112))()       # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        ctypes.c_uint32.from_buffer(limits, 16).value = 0x800                                     # LimitFlags: a helper may leave the job
        if _job:
            kernel.SetInformationJobObject(_job, 9, limits, len(limits))
    return _job


def mark(handle) -> None:
    """Mark a program just started for an AI (Windows; elsewhere its surroundings did that). A mark that cannot be made
    never stops the work. Windows refuses it for programs from its Store: JARVIS, which also gives out the window, then
    remembers them itself. (A coding job has a process of its own, which carries the mark: jcc/jobs.py.)"""
    if os.name != "nt" or not handle:
        return
    try:
        kernel = _kernel()
        if not kernel.AssignProcessToJobObject(_the_job(kernel), int(handle)):
            pid = int(kernel.GetProcessId(int(handle)))
            for gone in [one for one, since in list(_outside.items()) if _since(one) != since]:
                _outside.pop(gone, None)
            since = _since(pid)
            if since:
                _outside[pid] = since
    except (OSError, AttributeError, TypeError, ValueError):
        pass




def run(argv, timeout: float, **how) -> subprocess.CompletedProcess:
    """subprocess.run with its output kept, for a program an AI wrote or asked for."""
    with subprocess.Popen(argv, **{**how, "env": surroundings(how.get("env")), "stdout": subprocess.PIPE, "stderr": subprocess.PIPE}) as proc:
        mark(getattr(proc, "_handle", None))
        try:
            out, err = proc.communicate(timeout=timeout)
        except BaseException:
            proc.kill()
            raise
        return subprocess.CompletedProcess(argv, proc.returncode, out, err)


def _in_job(pid: int) -> bool:
    import ctypes
    from ctypes import wintypes
    kernel = _kernel()
    job = _the_job(kernel)
    if not job:                                              # (asked without one, Windows would answer for any job at all)
        return False
    process = kernel.OpenProcess(0x1000, False, pid)         # (only asked about, never touched)
    if not process:
        return False
    try:
        said = wintypes.BOOL()
        return bool(kernel.IsProcessInJob(process, job, ctypes.byref(said)) and said.value)
    finally:
        kernel.CloseHandle(process)


def _marked(pid: int) -> bool:
    """Whether this very program is marked, or remembered in place of a mark. (A number alone would not do: it is given
    again to another program later.)"""
    return pid in _outside and _outside[pid] == _since(pid) or _in_job(pid)


def _since(pid: int) -> int:
    """When a running program was started, as Windows counts it. 0 when that cannot be told."""
    from jcc import resilience
    return int(resilience.process_identity(pid) or 0)


def _desktop() -> int:
    """The program that shows the desktop, the taskbar and the Start menu (Windows)."""
    import ctypes
    from ctypes import wintypes
    user, pid = ctypes.WinDLL("user32"), wintypes.DWORD()
    user.GetShellWindow.restype = wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    window = user.GetShellWindow()
    if window:
        user.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return pid.value


def _opened_by_hand(pid: int, desktop=_desktop, marked=_marked, parents=None) -> bool:
    """Whether a marked program was opened from the desktop after all. When a command of an AI has started the desktop
    itself again, the desktop carries the mark, and so does everything its owner opens from it. (Only marked programs are
    followed upwards: JARVIS was opened from the desktop as well, and so what it starts for an AI would lead there too.)"""
    shell = desktop()
    if not shell:
        return False
    if parents is None:
        from jcc import shutdown
        parents = {row["pid"]: row["ppid"] for row in shutdown._asked_of_windows()}
    for _ in range(40):
        if pid == shell:
            return True
        if not pid or not marked(pid):
            return False
        pid = parents.get(pid, 0)
    return False


def _for_ai_on_windows(pid: int, desktop=_desktop, marked=_marked, parents=None, since=_since) -> bool:
    """Whether this program, or one that started it, is marked. Windows starts programs from its Store (its Python, for
    one) outside the job of whoever starts them. A number is given again to another program after its owner has ended, so
    a starter only counts when it is the older of the two. Where the way up cannot be seen, or reaches the desktop, the
    program is its owner's."""
    if parents is None:
        from jcc import shutdown
        parents = {row["pid"]: row["ppid"] for row in shutdown._asked_of_windows()}
    shell = desktop()
    for _ in range(40):
        if marked(pid):
            return not _opened_by_hand(pid, lambda: shell, marked, parents)
        starter = parents.get(pid, 0)
        if pid == shell or not starter or not 0 < since(starter) <= since(pid):
            return False
        pid = starter
    return False


def _seen(pid: int) -> tuple[bool, int]:
    """Whether this program's surroundings carry the word, and which program started it (Mac and Linux)."""
    if sys.platform == "linux":
        with open(f"/proc/{pid}/stat", "rb") as file:
            parent = int(file.read().rpartition(b")")[2].split()[1])
        try:
            with open(f"/proc/{pid}/environ", "rb") as file:
                return f"{WORD}=1".encode() in file.read().split(b"\0"), parent
        except PermissionError:                              # (a program that hides them: what started it still counts)
            return False, parent
    done = subprocess.run(["/bin/ps", "-E", "-ww", "-o", "ppid=,command=", "-p", str(pid)], capture_output=True, text=True, errors="replace", timeout=5)
    first, _, rest = done.stdout.strip().partition(" ")
    return f" {WORD}=1" in rest, int(first)


def for_ai(pid: int) -> bool:
    """Whether a running program works for an AI."""
    if os.name == "nt":
        return _for_ai_on_windows(pid)
    for _ in range(40):
        if pid <= 1:
            return False
        marked, parent = _seen(pid)
        if marked:
            return True
        pid = parent
    return False


def refuses(pid: int | None) -> bool:
    """Whether the window is kept from this caller. A JARVIS that was itself started by an AI (one being worked on) cannot
    tell its own window apart, and keeps it from nobody."""
    try:
        return bool(pid) and for_ai(int(pid)) and not for_ai(os.getpid())
    except (OSError, ValueError, IndexError, AttributeError, subprocess.SubprocessError):
        return False
