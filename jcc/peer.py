"""Which account of this computer is on the other end of a local connection.

JARVIS listens on this computer only, but a computer can have several people signed in. The window page carries the
access token, so it is only handed to programs running as the same account as JARVIS itself, on Windows, Mac and Linux.
"""
from __future__ import annotations

import ctypes
import os
import socket
import struct
import subprocess
import sys
import time
from ctypes import wintypes


def connect(port: int, timeout: float = 1.0) -> socket.socket:
    """A connection to a program on this computer. Where nothing listens it fails at once (OSError): left to itself,
    Windows asks again for two seconds before it says so, and a program that has just begun to listen is noticed late."""
    line = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if os.name == "nt":
            try:                                # SIO_TCP_INITIAL_RTO: the usual waiting time, and no second try
                told, size = ctypes.create_string_buffer(struct.pack("<HBx", 0xFFFF, 0xFE), 4), wintypes.DWORD()
                ctypes.windll.ws2_32.WSAIoctl(ctypes.c_size_t(line.fileno()), wintypes.DWORD(0x98000011), told, 4, None, 0, ctypes.byref(size), None, None)
            except (OSError, AttributeError):
                pass
        line.settimeout(timeout)
        line.connect(("127.0.0.1", port))
        return line
    except BaseException:
        line.close()
        raise


def _account_of(pid: int) -> str | None:
    """The account (as a SID string) that owns a process, or None if it cannot be read."""
    kernel32, advapi32 = ctypes.windll.kernel32, ctypes.windll.advapi32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    process = kernel32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
    if not process:
        return None
    token = wintypes.HANDLE()
    try:
        if not advapi32.OpenProcessToken(wintypes.HANDLE(process), 0x0008, ctypes.byref(token)):
            return None
        try:
            size = wintypes.DWORD()
            advapi32.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))
            buffer = ctypes.create_string_buffer(size.value or 256)
            if not advapi32.GetTokenInformation(token, 1, buffer, len(buffer), ctypes.byref(size)):
                return None
            sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]   # TOKEN_USER begins with a pointer to the SID
            text = ctypes.c_wchar_p()
            if not advapi32.ConvertSidToStringSidW(ctypes.c_void_p(sid), ctypes.byref(text)):
                return None
            try:
                return text.value
            finally:
                kernel32.LocalFree(text)
        finally:
            kernel32.CloseHandle(token)
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(process))


def _owner_of_connection(client_port: int, server_port: int) -> int | None:
    """The process id that opened the connection from 127.0.0.1:client_port to 127.0.0.1:server_port."""
    iphlpapi = ctypes.windll.iphlpapi
    size = wintypes.DWORD(0)
    iphlpapi.GetExtendedTcpTable(None, ctypes.byref(size), False, 2, 4, 0)   # IPv4, connections with their owning process
    for _ in range(3):
        buffer = ctypes.create_string_buffer(size.value + 4096)
        size = wintypes.DWORD(len(buffer))
        if iphlpapi.GetExtendedTcpTable(buffer, ctypes.byref(size), False, 2, 4, 0) == 0:
            break
    else:
        return None
    count = struct.unpack_from("<I", buffer, 0)[0]
    loopback = struct.unpack("<I", bytes((127, 0, 0, 1)))[0]
    for index in range(count):
        _, local_address, local_port, remote_address, remote_port, pid = struct.unpack_from("<IIIIII", buffer, 4 + index * 24)
        local, remote = ((local_port & 0xFF) << 8) | ((local_port >> 8) & 0xFF), ((remote_port & 0xFF) << 8) | ((remote_port >> 8) & 0xFF)
        if local == client_port and remote == server_port and local_address == loopback and remote_address == loopback:
            return pid
    return None


LOOPBACK = bytes((127, 0, 0, 1))


def _uid_linux(client_port: int, server_port: int) -> int | None:
    """The account that opened the connection, from the kernel's own list. None when it is not there (yet)."""
    for name, address in (("tcp", "0100007F" if sys.byteorder == "little" else "7F000001"), ("tcp6", None)):
        if address is None:                                  # (a program may reach 127.0.0.1 through an IPv6 socket)
            address = "0000000000000000FFFF00000100007F" if sys.byteorder == "little" else "00000000000000000000FFFF7F000001"
        try:
            with open(f"/proc/net/{name}", encoding="ascii") as rows:
                next(rows, None)
                for row in rows:
                    part = row.split()
                    if part[1] == f"{address}:{client_port:04X}" and part[2] == f"{address}:{server_port:04X}":
                        return int(part[7]) if part[9] != "0" else None    # (no inode: not taken up by a program, so nobody's yet)
        except OSError:
            continue
    return None


def _mac_list() -> bytes:
    """macOS's own list of connections, each with the account that opened it. Empty when it is not given."""
    libc = ctypes.CDLL(None, use_errno=True)
    libc.sysctlbyname.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.c_void_p, ctypes.c_size_t]
    name, size = b"net.inet.tcp.pcblist_n", ctypes.c_size_t(0)
    if libc.sysctlbyname(name, None, ctypes.byref(size), None, 0):
        return bytes(4)
    size = ctypes.c_size_t(size.value + 65536)
    buffer = ctypes.create_string_buffer(size.value)
    if libc.sysctlbyname(name, buffer, ctypes.byref(size), None, 0):
        return bytes(4)
    return buffer.raw[:size.value]


def _uid_mac(client_port: int, server_port: int) -> int | None:
    return _uid_in_list(_mac_list(), client_port, server_port)


def _rows(data: bytes):
    """Reads that list: a head, then for each connection a few records (length, kind, ...): 0x10 its addresses, 1 its socket.
    Gives for each its near port, far port, near address, far address and account."""
    at, ends = struct.unpack_from("=I", data, 0)[0], None
    while at + 8 <= len(data):
        length, kind = struct.unpack_from("=II", data, at)
        if length <= 24:                                     # (the tail, as long as the head)
            return
        if kind == 0x10:
            far, near = struct.unpack_from("!HH", data, at + 16)
            ends = (near, far, data[at + 76:at + 80], data[at + 60:at + 64])
        elif kind == 1 and ends:
            yield (*ends, struct.unpack_from("=I", data, at + 64)[0])
            ends = None
        at += (length + 7) & ~7


def _uid_in_list(data: bytes, client_port: int, server_port: int) -> int | None:
    return next((uid for near, far, here, there, uid in _rows(data)
                 if (near, far) == (client_port, server_port) and here == LOOPBACK == there), None)


def _listening(port: int) -> int | None:
    """The account whose program answers on 127.0.0.1:port (Mac and Linux). One that listens on this very address is asked
    before one that listens on every address, as the system does it. None when it cannot be told."""
    found: dict[bool, set[int]] = {True: set(), False: set()}
    if sys.platform == "darwin":
        for near, far, here, _, uid in _rows(_mac_list()):
            if near == port and far == 0 and here in (LOOPBACK, bytes(4)):
                found[here == LOOPBACK].add(uid)
    elif sys.platform == "linux":
        here = ("0100007F", "0000000000000000FFFF00000100007F") if sys.byteorder == "little" else ("7F000001", "00000000000000000000FFFF7F000001")
        for name in ("tcp", "tcp6"):
            try:
                with open(f"/proc/net/{name}", encoding="ascii") as rows:
                    for part in (row.split() for row in rows):
                        address, _, number = part[1].partition(":")
                        if part[3] == "0A" and number == f"{port:04X}" and (address in here or not address.strip("0")):
                            found[address in here].add(int(part[7]))
            except OSError:
                continue
    uids = found[True] or found[False]
    return uids.pop() if len(uids) == 1 else None


def _mine_by_lsof(client_port: int, server_port: int) -> bool | None:
    """Slower, but it does not depend on how macOS lays out its list: does a program of this account hold that connection?"""
    try:
        done = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-u", str(os.geteuid()), f"-iTCP@127.0.0.1:{client_port}", "-Fn"],
                              capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    return True if f"n127.0.0.1:{client_port}->127.0.0.1:{server_port}" in done.stdout.splitlines() else None


def _same_uid(client_port: int, server_port: int) -> bool | None:
    look = {"linux": _uid_linux, "darwin": _uid_mac}.get(sys.platform)
    if look is None:
        return None
    until = time.monotonic() + 0.5
    while True:
        try:
            uid = look(client_port, server_port)
        except (OSError, ValueError, IndexError, struct.error, AttributeError):
            uid = None
        if uid is not None:
            if uid == os.geteuid():
                return True
            if sys.platform == "linux":
                return False
            break                                            # (macOS: asked a second way before its owner is turned away)
        if time.monotonic() >= until:
            break
        time.sleep(0.02)                                     # (a connection of this very moment may not be in the list yet)
    if sys.platform == "darwin" and _mine_by_lsof(client_port, server_port):
        return True
    return None if uid is None else False


def answered_by_me(client_port: int, server_port: int) -> bool | None:
    """The same question asked from the calling side: is the program that answers on server_port this account's own?
    True if it is, False if it belongs to another account, None if unknown. To be asked while the connection is open.

    (Seen from the answering program, the connection runs from its port to the caller's: the same table, read the
    other way round. On Mac and Linux the account that listens on the port is asked for instead: that can still be told
    when the answer has already been given and the connection closed.)"""
    if os.name != "nt":
        try:
            uid = _listening(int(server_port))
        except (OSError, ValueError, IndexError, struct.error, AttributeError):
            uid = None
        if uid is not None:
            return uid == os.geteuid()
    return same_user(server_port, client_port)


def caller(client_port: int, server_port: int) -> int | None:
    """The process that opened this connection, or None when it cannot be told."""
    try:
        if os.name == "nt":
            return _owner_of_connection(int(client_port), int(server_port))
        if sys.platform == "darwin":
            done = subprocess.run(["/usr/sbin/lsof", "-nP", "-a", "-u", str(os.geteuid()), f"-iTCP@127.0.0.1:{int(client_port)}", "-Fpn"],
                                  capture_output=True, text=True, timeout=5)
            pid = None
            for line in done.stdout.splitlines():
                pid = int(line[1:]) if line.startswith("p") else pid
                if line == f"n127.0.0.1:{int(client_port)}->127.0.0.1:{int(server_port)}":
                    return pid
            return None
        return _pid_linux(int(client_port), int(server_port))
    except (OSError, ValueError, IndexError, struct.error, AttributeError, subprocess.SubprocessError):
        return None


def _pid_linux(client_port: int, server_port: int) -> int | None:
    inode = None
    for name in ("tcp", "tcp6"):
        with open(f"/proc/net/{name}", encoding="ascii") as rows:
            for part in (row.split() for row in rows):
                if part[1].endswith(f"0100007F:{client_port:04X}") and part[2].endswith(f"0100007F:{server_port:04X}"):
                    inode = part[9]
    if inode in (None, "0"):
        return None
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            if any(os.readlink(f"/proc/{pid}/fd/{one}") == f"socket:[{inode}]" for one in os.listdir(f"/proc/{pid}/fd")):
                return int(pid)
        except OSError:                                      # (ended meanwhile, or somebody else's)
            continue
    return None


def same_user(client_port: int, server_port: int) -> bool | None:
    """True if the caller runs as the same account, False if it is another account, None if unknown."""
    if os.name != "nt":
        return _same_uid(int(client_port), int(server_port))
    try:
        pid = _owner_of_connection(int(client_port), int(server_port))
        if not pid:
            return None
        theirs, mine = _account_of(pid), _account_of(os.getpid())
        if not theirs or not mine:
            # A process we may not even look at belongs to someone else (or to the system).
            return False if mine and not theirs else None
        return theirs == mine
    except (OSError, ValueError, struct.error, AttributeError):
        return None
