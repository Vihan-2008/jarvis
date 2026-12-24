"""A small WebSocket client, enough for one live connection to an AI service (jcc/gemini_live.py).

JARVIS carries its own Python and adds no packages to it, and Python has no WebSocket client of its own. This is the part
of the standard (RFC 6455) such a connection needs: the opening handshake, text and binary messages in both directions
(long ones in pieces), ping and pong, and closing. Nothing else: no extensions, no compression.

One thread may send while another receives; two may not send at once (a lock sees to that).
"""
from __future__ import annotations

import base64
import hashlib
import os
import socket
import ssl
import struct
import threading
from urllib.parse import urlsplit

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MOST = 32 * 1024 * 1024          # no message this large is expected: a longer one ends the connection


class Closed(OSError):
    """The connection is over: closed by the other side (code, reason), or lost."""

    def __init__(self, code: int = 1006, reason: str = ""):
        super().__init__(f"closed ({code}) {reason}".strip())
        self.code, self.reason = code, reason


class Connection:
    def __init__(self, url: str, headers: dict | None = None, timeout: float = 15.0, context: ssl.SSLContext | None = None):
        """Open it. url: ws:// or wss://. Raises OSError when it cannot be opened (the reason is never the address, which
        may carry a key)."""
        parts = urlsplit(url)
        secure = parts.scheme == "wss"
        if parts.scheme not in ("ws", "wss") or not parts.hostname:
            raise OSError("not a WebSocket address")
        port = parts.port or (443 if secure else 80)
        raw = socket.create_connection((parts.hostname, port), timeout=timeout)
        try:
            self.sock = (context or ssl.create_default_context()).wrap_socket(raw, server_hostname=parts.hostname) if secure else raw
            key = base64.b64encode(os.urandom(16)).decode()
            path = (parts.path or "/") + ("?" + parts.query if parts.query else "")
            lines = [f"GET {path} HTTP/1.1", f"Host: {parts.hostname}" + ("" if port in (80, 443) else f":{port}"), "Upgrade: websocket", "Connection: Upgrade",
                     f"Sec-WebSocket-Key: {key}", "Sec-WebSocket-Version: 13"]
            lines += [f"{name}: {value}" for name, value in (headers or {}).items() if "\n" not in str(value) and "\r" not in str(value)]
            self.sock.sendall(("\r\n".join(lines) + "\r\n\r\n").encode("ascii", "replace"))
            self.buffer = b""
            head = self._until(b"\r\n\r\n").decode("latin-1")
            status = head.split("\r\n", 1)[0]
            answers = {name.strip().lower(): value.strip() for name, _, value in (line.partition(":") for line in head.split("\r\n")[1:])}
            wanted = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
            if " 101" not in status or answers.get("sec-websocket-accept") != wanted:
                raise OSError("the service did not open a live connection: " + status[:80])
        except BaseException:
            raw.close()
            raise
        self.sock.settimeout(None)
        self.sending, self.open = threading.Lock(), True

    # ------------------------------------------------------------------ reading
    def _until(self, mark: bytes) -> bytes:
        while mark not in self.buffer:
            more = self.sock.recv(4096)
            if not more:
                raise Closed(1006, "lost")
            self.buffer += more
            if len(self.buffer) > 65536:
                raise OSError("too long an answer")
        head, _, self.buffer = self.buffer.partition(mark)
        return head

    def _exactly(self, count: int) -> bytes:
        while len(self.buffer) < count:
            more = self.sock.recv(max(4096, min(count - len(self.buffer), 1 << 20)))
            if not more:
                raise Closed(1006, "lost")
            self.buffer += more
        out, self.buffer = self.buffer[:count], self.buffer[count:]
        return out

    def receive(self, timeout: float | None = None):
        """The next message: text as str, binary as bytes. Raises Closed when the connection is over, TimeoutError when
        nothing came in `timeout` seconds (the connection stays open)."""
        if not self.open:
            raise Closed()
        self.sock.settimeout(timeout)
        whole, kind = b"", None
        try:
            while True:
                first, second = self._exactly(2)
                final, opcode, size = bool(first & 0x80), first & 0x0F, second & 0x7F
                if size == 126:
                    size = struct.unpack(">H", self._exactly(2))[0]
                elif size == 127:
                    size = struct.unpack(">Q", self._exactly(8))[0]
                if size > MOST or len(whole) + size > MOST:
                    self.close(1009)
                    raise Closed(1009, "too large")
                mask = self._exactly(4) if second & 0x80 else None
                data = self._exactly(size)
                if mask:
                    data = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
                if opcode == 0x9:                       # ping: answered at once
                    self._frame(0xA, data)
                elif opcode == 0xA:
                    pass
                elif opcode == 0x8:
                    code = struct.unpack(">H", data[:2])[0] if len(data) >= 2 else 1005
                    reason = data[2:].decode("utf-8", "replace")
                    self.close(code if 1000 <= code < 5000 else 1000)
                    raise Closed(code, reason)
                else:
                    kind = opcode if opcode else kind
                    whole += data
                    if final:
                        return whole.decode("utf-8", "replace") if kind == 0x1 else whole
        except socket.timeout:
            if whole:                                  # (half a message and then silence: it cannot be picked up again)
                self.close(1002)
                raise Closed(1006, "lost") from None
            raise TimeoutError("nothing yet") from None
        except (OSError, ssl.SSLError) as problem:
            if isinstance(problem, (Closed, TimeoutError)):
                raise
            self.open = False
            raise Closed(1006, "lost") from None

    # ------------------------------------------------------------------ writing
    def _frame(self, opcode: int, data: bytes) -> None:
        mask = os.urandom(4)
        size = len(data)
        head = bytes([0x80 | opcode]) + (bytes([0x80 | size]) if size < 126 else bytes([0x80 | 126]) + struct.pack(">H", size) if size < 65536 else
                                         bytes([0x80 | 127]) + struct.pack(">Q", size))
        if size > 4096:                                 # (a long message is masked by whole words, not byte by byte)
            number = int.from_bytes(data, "big") ^ int.from_bytes((mask * (size // 4 + 1))[:size], "big")
            masked = number.to_bytes(size, "big")
        else:
            masked = bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))
        with self.sending:
            if not self.open:
                raise Closed()
            try:
                self.sock.sendall(head + mask + masked)
            except (OSError, ssl.SSLError):
                self.open = False
                raise Closed(1006, "lost") from None

    def send(self, message) -> None:
        """Send one message: str as text, bytes as binary."""
        if isinstance(message, str):
            self._frame(0x1, message.encode("utf-8"))
        else:
            self._frame(0x2, bytes(message))

    def close(self, code: int = 1000) -> None:
        if not getattr(self, "open", False):
            return
        try:
            self._frame(0x8, struct.pack(">H", code))
        except OSError:
            pass
        self.open = False
        try:
            self.sock.close()
        except OSError:
            pass
