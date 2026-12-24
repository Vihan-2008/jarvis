"""The protected file that carries JARVIS to another computer: how it is locked, and how it is read back.

What is in it, and what may be done with that, is jcc/moving.py. Here is only the envelope. It is made of standard parts
that come with Python (scrypt, SHAKE-256, HMAC-SHA256), so it needs nothing else and is the same on Windows and on a Mac.
Nobody outside has reviewed how they are put together.

The code is made by JARVIS, never chosen: 20 random characters (100 bits) and 5 that catch a typing mistake.

    file    =  "JARVISMV" | version (1) | salt (16) | T_h (32) | piece 0 | piece 1 | ...
    piece i =  length (4) | C | T (32)

    K_enc | K_mac  =  scrypt(the 20 characters, salt)
    T_h  =  HMAC(K_mac, "hdr" | the first 25 bytes)
    C    =  plain  XOR  SHAKE-256(K_enc | 104 zero bytes | "enc" | i)
    T    =  HMAC(K_mac, "chk" | T_h | i | 1 if it is the last piece, else 0 | length | C)

Every piece but the last is exactly 1 MiB, and the file ends with the last one. So a piece that was changed, moved, left
out or added, and a file that was cut off, are all refused. A piece is checked before anything in it is looked at."""
import hashlib
import hmac
import secrets
import struct
from pathlib import Path

MAGIC, VERSION = b"JARVISMV", 1
PIECE = 1 << 20
MOST_PIECES = 1 << 16                       # 64 GB
HEAD = len(MAGIC) + 1 + 16 + 32
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"  # (Crockford's: no I, L, O or U, which are easily misread)
GROUPS = 5


class MoveError(ValueError):
    """Something the person is told, in a plain sentence. Nothing was changed."""


class WrongCode(MoveError):
    pass


DAMAGED = "This file is damaged or was cut off, so nothing was brought in. Copy it from the other computer again, or save a new one there."


# ------------------------------------------------------------------------------------------------------------- the code

def _double(value: int) -> int:
    value <<= 1
    return value ^ 0b100101 if value & 32 else value          # (in the field of 32 elements, x^5 + x^2 + 1)


def _check(values, group: int) -> int:
    total = 0
    for value in reversed(values):                            # v1 + 2*v2 + 4*v3 + 8*v4
        total = _double(total) ^ value
    return total ^ group


def new_code() -> str:
    groups = []
    for group in range(GROUPS):
        values = [secrets.randbelow(32) for _ in range(4)]
        groups.append("".join(LETTERS[v] for v in [*values, _check(values, group)]))
    return "-".join(groups)


def read_code(text) -> str:
    """The 20 characters that count, or what is wrong with what was typed (which group, so only that one is looked at again)."""
    plain = "".join(str(text or "").upper().split()).replace("-", "").replace("\u2013", "").replace("\u2014", "")
    plain = plain.replace("O", "0").replace("I", "1").replace("L", "1")
    if not plain:
        raise WrongCode("Type the code that the other computer showed.")
    if any(letter not in LETTERS for letter in plain):
        raise WrongCode("The code has only letters and numbers, and never a U. Look at it once more.")
    if len(plain) != GROUPS * 5:
        raise WrongCode(f"The code has {GROUPS * 5} letters and numbers. This has {len(plain)}.")
    kept = ""
    for group in range(GROUPS):
        values = [LETTERS.index(letter) for letter in plain[group * 5:group * 5 + 5]]
        if _check(values[:4], group) != values[4]:
            raise WrongCode(f"There is a typing mistake in group {group + 1} of the code.")
        kept += plain[group * 5:group * 5 + 4]
    return kept


# ------------------------------------------------------------------------------------------------------------- the lock

def _keys(code: str, salt: bytes) -> tuple[bytes, bytes]:
    made = hashlib.scrypt(read_code(code).encode("ascii"), salt=salt, n=1 << 15, r=8, p=1, maxmem=1 << 26, dklen=64)
    return made[:32], made[32:]


def _mac(key: bytes, *parts: bytes) -> bytes:
    made = hmac.new(key, digestmod=hashlib.sha256)
    for part in parts:
        made.update(part)
    return made.digest()


def _turn(key: bytes, number: int, data: bytes) -> bytes:
    """Lock or unlock one piece (the same step does both)."""
    stream = hashlib.shake_256(key + bytes(104) + b"enc" + struct.pack(">Q", number)).digest(len(data))
    return (int.from_bytes(data, "little") ^ int.from_bytes(stream, "little")).to_bytes(len(data), "little")


def _tag(key: bytes, head: bytes, number: int, last: bool, data: bytes) -> bytes:
    return _mac(key, b"chk", head, struct.pack(">Q", number), b"\1" if last else b"\0", struct.pack(">I", len(data)), data)


class Writer:
    """Writes the file piece by piece, so nothing readable is ever put on the disk. `close` ends it: without that it is cut off."""

    def __init__(self, stream, code: str, salt: bytes | None = None):
        salt = salt or secrets.token_bytes(16)
        self.stream, self.number, self.waiting = stream, 0, bytearray()
        self.enc, self.mac = _keys(code, salt)
        first = MAGIC + bytes([VERSION]) + salt
        self.head = _mac(self.mac, b"hdr", first)
        stream.write(first + self.head)

    def _piece(self, data: bytes, last: bool) -> None:
        if self.number >= MOST_PIECES:
            raise MoveError("There is more here than one file can carry.")
        locked = _turn(self.enc, self.number, data)
        self.stream.write(struct.pack(">I", len(locked)) + locked + _tag(self.mac, self.head, self.number, last, locked))
        self.number += 1

    def write(self, data: bytes) -> None:
        self.waiting += data
        while len(self.waiting) > PIECE:                       # (a full piece is kept back: it may be the last)
            self._piece(bytes(self.waiting[:PIECE]), False)
            del self.waiting[:PIECE]

    def close(self) -> None:
        self._piece(bytes(self.waiting), True)
        self.waiting.clear()


class Reader:
    """Reads the file from the start. What `read` returns was checked; that the file is whole is only known once `ended`."""

    def __init__(self, stream, code: str):
        first = _exactly(stream, HEAD, "That is not a file JARVIS saved for moving to another computer.")
        if first[:8] != MAGIC:
            raise MoveError("That is not a file JARVIS saved for moving to another computer.")
        if first[8] != VERSION:
            raise MoveError("A newer JARVIS made this file. Update JARVIS here, then open it again.")
        self.stream, self.number, self.ready, self.ended = stream, 0, bytearray(), False
        self.id = first[9:25].hex()
        self.enc, self.mac = _keys(code, first[9:25])
        self.head = first[25:]
        if not hmac.compare_digest(self.head, _mac(self.mac, b"hdr", first[:25])):
            raise WrongCode("That code does not open this file. Each file has a code of its own: use the one shown when this one was saved.")

    def _next(self) -> None:
        size = struct.unpack(">I", _exactly(self.stream, 4))[0]
        if size > PIECE or self.number >= MOST_PIECES:
            raise MoveError(DAMAGED)
        locked, tag = _exactly(self.stream, size), _exactly(self.stream, 32)
        if hmac.compare_digest(tag, _tag(self.mac, self.head, self.number, False, locked)):
            if size != PIECE:
                raise MoveError(DAMAGED)
        elif hmac.compare_digest(tag, _tag(self.mac, self.head, self.number, True, locked)):
            if self.stream.read(1):
                raise MoveError(DAMAGED)
            self.ended = True
        else:
            raise MoveError(DAMAGED)
        self.ready += _turn(self.enc, self.number, locked)
        self.number += 1

    def read(self, size: int) -> bytes:
        """Exactly this many bytes; fewer only when the file ends there."""
        while len(self.ready) < size and not self.ended:
            self._next()
        out = bytes(self.ready[:size])
        del self.ready[:size]
        return out


def _exactly(stream, size: int, why: str = DAMAGED) -> bytes:
    data = stream.read(size)
    if len(data) != size:
        raise MoveError(why)
    return data


def is_one(path) -> bool:
    try:
        with Path(path).open("rb") as stream:
            return stream.read(8) == MAGIC
    except OSError:
        return False
