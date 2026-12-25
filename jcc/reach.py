"""Can the services that answer be reached at all? Asked while an answer is waited for, so that its owner hears of a lost
connection in a moment instead of watching JARVIS wait.

The programs that bring Claude and ChatGPT try again by themselves for minutes, and say nothing meanwhile that tells a slow
connection from none. So a connection is opened to the same address, in the same way (through the proxy they would use), and
closed again: nothing is sent. What is found is one of

  "yes"      it answers, however slow the answer itself is
  "no"       it certainly does not: its name is not found, there is no way there, or the connection is refused
  "silent"   nothing came back in time: no internet behind the router, or a very slow one
  "unknown"  it cannot be told from here (another kind of proxy): nothing may be concluded from it
"""
from __future__ import annotations

import base64
import os
import socket
import sys
import threading
import time
import urllib.request
from urllib.parse import unquote, urlparse

YES, NO, SILENT, UNKNOWN = "yes", "no", "silent", "unknown"


def place(address: str) -> str:
    """"host:port" of a web address, or "" for one on this computer (or none at all)."""
    try:
        parts = urlparse(address if "//" in address else "//" + address)
        host, port = parts.hostname or "", parts.port or (80 if parts.scheme == "http" else 443)
    except ValueError:
        return ""
    return "" if host in ("", "localhost", "127.0.0.1", "::1") or host.endswith(".localhost") else (f"[{host}]" if ":" in host else host) + f":{port}"


def _another_way() -> bool:
    """Does this computer send its web traffic through a proxy that is only written in its settings? A program may use it or not."""
    if urllib.request.getproxies():
        return True
    if sys.platform != "win32":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
            return bool(winreg.QueryValueEx(key, "AutoConfigURL")[0])
    except OSError:
        return False


def _open(host: str, port: int, patience: float) -> tuple[str, socket.socket | None]:
    end, found = time.monotonic() + patience, NO
    try:
        rows = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError:
        return NO, None
    for left, (family, kind, proto, _, address) in zip(range(len(rows), 0, -1), rows):
        try:
            line = socket.socket(family, kind, proto)
        except OSError:
            continue                                        # (a kind of address this computer does not know)
        line.settimeout(max(0.2, (end - time.monotonic()) / left))      # (one that is silent does not take the time of the others)
        try:
            line.connect(address)
            return YES, line
        except TimeoutError:
            found = SILENT
        except OSError:
            pass
        line.close()
    return found, None


def _one(where: str, patience: float) -> str:
    parts = urlparse("//" + where)
    host, port = parts.hostname or "", parts.port or 443
    set_ = urllib.request.getproxies_environment()
    proxy = "" if urllib.request.proxy_bypass_environment(host, set_) else set_.get("https") or set_.get("all") or ""
    if not proxy:
        found, line = _open(host, port, patience)
        if line:
            line.close()
        return found if found == YES or not _another_way() else UNKNOWN
    via = urlparse(proxy if "//" in proxy else "http://" + proxy)
    if via.scheme != "http" or not via.hostname:
        return UNKNOWN
    found, line = _open(via.hostname, via.port or 80, patience)
    if line is None:
        return found
    with line:
        who = "Proxy-Authorization: Basic " + base64.b64encode(f"{unquote(via.username)}:{unquote(via.password or '')}".encode()).decode() + "\r\n" if via.username else ""
        try:
            line.settimeout(patience)
            line.sendall(f"CONNECT {where} HTTP/1.1\r\nHost: {where}\r\n{who}\r\n".encode())
            answer = line.recv(64).split(b" ")
        except TimeoutError:
            return SILENT
        except OSError:
            return UNKNOWN
    code = answer[1][:3] if len(answer) > 1 else b""
    return YES if code == b"200" else NO if code in (b"502", b"503", b"504") else UNKNOWN


def look(places, patience: float = 1.5) -> dict[str, str]:
    """What is found for each place ("host:port"), all asked at once, within `patience` seconds."""
    found: dict[str, str] = {}

    def ask(where: str) -> None:
        try:
            found[where] = _one(where, patience)
        except Exception:  # noqa: BLE001 - only a hint: a surprise here must never cost an answer
            found[where] = UNKNOWN
    asking = [threading.Thread(target=ask, args=(where,), daemon=True, name="reach") for where in places]
    for one in asking:
        one.start()
    end = time.monotonic() + patience + 0.1
    for one in asking:                                      # (looking a name up cannot be cut short: it is simply not waited for)
        one.join(max(0.0, end - time.monotonic()))
    return {where: found.get(where, SILENT) for where in places}


class Watch:
    """Looks after one wait for a first word. `lost` is set, once, when nothing can be reached and nothing has come: then
    `give_up` is called, which ends the wait. A slow connection only has `slow` called, and goes on being waited for."""
    FIRST, AGAIN, PATIENCE = 0.4, 0.4, 8.0

    def __init__(self, where: str, look, slow, give_up):
        self.where, self.look, self.slow, self.give_up = where, look, slow, give_up
        self.lost, self.over, self.lock = False, threading.Event(), threading.Lock()
        threading.Thread(target=self._run, daemon=True, name="reach-watch").start()

    def heard(self) -> bool:
        """The first word is here (or the wait is over anyway). False: too late, the wait has been given up."""
        with self.lock:
            self.over.set()
            return not self.lost

    def _run(self) -> None:
        pause, gone, silent = self.FIRST, 0, 0
        while not self.over.wait(pause):
            found = self.look([self.where], self.PATIENCE if silent else 1.2).get(self.where, UNKNOWN)
            if found == NO:
                gone, pause = gone + 1, self.AGAIN          # (asked twice: a connection just coming back is not called lost)
            elif found == SILENT:
                gone, silent, pause = 0, silent + 1, 0.1
                if silent == 1 and not self.over.is_set():
                    self.slow()
            else:
                gone, silent, pause = 0, 0, 10.0
            if gone >= 2 or silent >= 3:
                with self.lock:
                    if self.over.is_set():
                        return
                    self.lost = True
                    self.over.set()
                self.give_up()
                return
