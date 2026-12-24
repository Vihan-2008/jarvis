"""The small WebSocket client (jcc/wsclient.py), against a server of its own on this computer: nothing leaves it."""
import base64
import hashlib
import socket
import struct
import threading
import unittest

from jcc import wsclient


class Server:
    """One connection's worth of WebSocket server, scripted by the test. It checks that what the client sends is masked."""

    def __init__(self, accept=True):
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(1)
        self.port, self.accept, self.got, self.sock, self.head = self.listener.getsockname()[1], accept, [], None, ""
        self.ready = threading.Event()
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        self.sock, _ = self.listener.accept()
        data = b""
        while b"\r\n\r\n" not in data:
            data += self.sock.recv(4096)
        self.head = data.decode("latin-1")
        key = next(line.split(":", 1)[1].strip() for line in self.head.split("\r\n") if line.lower().startswith("sec-websocket-key"))
        answer = base64.b64encode(hashlib.sha1((key + wsclient.GUID).encode()).digest()).decode() if self.accept is True else "wrong"
        status = "101 Switching Protocols" if self.accept else "403 Forbidden"
        self.sock.sendall(f"HTTP/1.1 {status}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {answer}\r\n\r\n".encode())
        self.ready.set()

    def frame(self, opcode, data=b"", final=True):
        size = len(data)
        head = bytes([(0x80 if final else 0) | opcode]) + (bytes([size]) if size < 126 else bytes([126]) + struct.pack(">H", size) if size < 65536 else
                                                           bytes([127]) + struct.pack(">Q", size))
        self.sock.sendall(head + data)

    def read(self):
        """One frame from the client: (opcode, its data unmasked). Fails the test if it was not masked."""
        def exactly(count):
            out = b""
            while len(out) < count:
                more = self.sock.recv(count - len(out))
                if not more:
                    raise OSError("gone")
                out += more
            return out
        first, second = exactly(2)
        assert second & 0x80, "a client must mask what it sends"
        size = second & 0x7F
        size = struct.unpack(">H", exactly(2))[0] if size == 126 else struct.unpack(">Q", exactly(8))[0] if size == 127 else size
        mask = exactly(4)
        data = exactly(size)
        return first & 0x0F, bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))

    def close(self):
        for sock in (self.sock, self.listener):
            try:
                sock and sock.close()
            except OSError:
                pass


class TestTheConnection(unittest.TestCase):
    def setUp(self):
        self.server = Server()
        self.addCleanup(self.server.close)

    def connect(self, **more):
        link = wsclient.Connection(f"ws://127.0.0.1:{self.server.port}/live?key=secret-key", **more)
        self.addCleanup(link.close)
        self.server.ready.wait(2)
        return link

    def test_messages_go_both_ways_short_and_long(self):
        link = self.connect(headers={"X-Test": "1"})
        self.assertIn("GET /live?key=secret-key HTTP/1.1", self.server.head)
        self.assertIn("X-Test: 1", self.server.head)
        link.send("hello")
        self.assertEqual(self.server.read(), (1, b"hello"))
        long = "picture " * 20000                          # (a frame of the screen is this long and longer)
        link.send(long)
        self.assertEqual(self.server.read(), (1, long.encode()))
        link.send(b"\x00\x01\x02")
        self.assertEqual(self.server.read(), (2, b"\x00\x01\x02"))
        self.server.frame(1, "héllo".encode("utf-8"))
        self.assertEqual(link.receive(2), "héllo")
        big = b"x" * 70000
        self.server.frame(2, big)
        self.assertEqual(link.receive(2), big)

    def test_a_message_in_pieces_is_put_together_and_a_ping_in_between_is_answered(self):
        link = self.connect()
        self.server.frame(1, b"one ", final=False)
        self.server.frame(9, b"are you there")
        self.server.frame(0, b"two ", final=False)
        self.server.frame(0, b"three")
        self.assertEqual(link.receive(2), "one two three")
        self.assertEqual(self.server.read(), (10, b"are you there"))

    def test_nothing_yet_is_not_the_end(self):
        link = self.connect()
        with self.assertRaises(TimeoutError):
            link.receive(0.2)
        self.server.frame(1, b"now")
        self.assertEqual(link.receive(2), "now")

    def test_the_other_side_closing_says_why(self):
        link = self.connect()
        self.server.frame(8, struct.pack(">H", 1008) + b"no input for 120 seconds")
        with self.assertRaises(wsclient.Closed) as caught:
            link.receive(2)
        self.assertEqual((caught.exception.code, caught.exception.reason), (1008, "no input for 120 seconds"))
        self.assertFalse(link.open)
        with self.assertRaises(wsclient.Closed):
            link.send("more")

    def test_a_lost_connection_is_closed_not_an_endless_wait(self):
        link = self.connect()
        self.server.sock.close()
        with self.assertRaises(wsclient.Closed):
            link.receive(2)

    def test_closing_tells_the_other_side(self):
        link = self.connect()
        link.close()
        self.assertEqual(self.server.read(), (8, struct.pack(">H", 1000)))
        link.close()                                       # (twice is harmless)


class TestOpening(unittest.TestCase):
    def test_a_service_that_refuses_and_one_that_answers_wrongly_are_errors_without_the_address_in_them(self):
        for accept in (False, "wrong"):
            server = Server(accept)
            self.addCleanup(server.close)
            with self.assertRaises(OSError) as caught:
                wsclient.Connection(f"ws://127.0.0.1:{server.port}/live?key=secret-key")
            self.assertNotIn("secret-key", str(caught.exception))

    def test_only_websocket_addresses(self):
        with self.assertRaises(OSError):
            wsclient.Connection("https://example.com/")


if __name__ == "__main__":
    unittest.main()
