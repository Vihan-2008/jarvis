"""Where a path really leads, as this computer itself answers once the file is open.

A path can be written in many ways (links, short names, dots and spaces, the network), and judging how it is written never
ends. So the file, or its nearest folder when it is not there yet, is opened for a moment and the system is asked what was
opened. Opening it here creates, empties and changes nothing. What was judged is then opened again by that name, and asked
once more before a byte is read or written (opened), so nothing can be put in its place in between."""
from __future__ import annotations

import os
import stat
import sys
import unicodedata

WINDOWS = os.name == "nt"

if WINDOWS:
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _kernel.CreateFileW.restype = wintypes.HANDLE
    _kernel.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    _kernel.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    _kernel.CloseHandle.argtypes = [wintypes.HANDLE]


def _named(handle) -> str:
    """The full, long name of what is open. Raises OSError where the system cannot tell."""
    room = ctypes.create_unicode_buffer(33_000)
    if not 0 < _kernel.GetFinalPathNameByHandleW(handle, room, len(room), 0) < len(room):
        raise ctypes.WinError(ctypes.get_last_error())
    name = room.value
    return "\\\\" + name[8:] if name.startswith("\\\\?\\UNC\\") else name.removeprefix("\\\\?\\")


def of(number: int) -> str:
    """The same for a file Python has open (its fileno)."""
    if WINDOWS:
        return _named(msvcrt.get_osfhandle(number))
    if sys.platform == "darwin":
        import fcntl
        return os.fsdecode(fcntl.fcntl(number, fcntl.F_GETPATH, bytes(1024)).split(b"\0", 1)[0])
    return os.readlink(f"/proc/self/fd/{number}")


def _plain(path: str) -> bool:
    """Whether no part of a path is a link or a short name. (Some memory and mounted disks cannot name their files.)"""
    while "~" not in path and not getattr(os.lstat(path), "st_file_attributes", 0x400) & 0x400:
        above = os.path.dirname(path)
        if above == path:
            return True
        path = above
    return False


def led(path: str) -> str:
    """Where something that is there really is. Raises OSError where that cannot be told."""
    if not WINDOWS:
        if not stat.S_IFMT(os.stat(path).st_mode) in (stat.S_IFREG, stat.S_IFDIR):      # (a device is not opened only to look)
            return os.path.realpath(path, strict=True)
        try:
            number = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except PermissionError:
            return os.path.realpath(path, strict=True)
        try:
            return of(number)
        finally:
            os.close(number)
    handle = _kernel.CreateFileW(path, 0, 7, None, 3, 0x02000000, None)      # (no right to read or write, only what is there, folders too)
    if handle in (None, wintypes.HANDLE(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return _named(handle)
    except OSError:
        if _plain(os.path.abspath(path)):
            return os.path.abspath(path)
        raise
    finally:
        _kernel.CloseHandle(handle)


def same(one: str, other: str) -> bool:
    if sys.platform == "darwin":                       # (some of its disks spell an accent in two characters)
        one, other = unicodedata.normalize("NFC", one), unicodedata.normalize("NFC", other)
    return os.path.normcase(one) == os.path.normcase(other)


def opened(real: str, mode: str, **how):
    """Open what was judged, by its real name, and make sure that it is still that file. Raises OSError when it is not."""
    file = open(real, mode, **how)
    try:
        try:
            now = of(file.fileno())
        except OSError:
            now = led(real)
        if not same(now, real):
            raise OSError("another file is in its place now")
    except BaseException:
        file.close()
        raise
    return file
