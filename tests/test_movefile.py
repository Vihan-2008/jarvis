"""The protected file for moving to another computer (jcc/movefile.py): the lock itself."""
import hashlib
import hmac
import io
import struct
import unittest

from jcc import movefile as mf


def fixed_code():
    """A code made of known letters, with the check letters worked out."""
    groups = []
    for group in range(mf.GROUPS):
        values = [(group * 4 + n) % 32 for n in range(4)]
        groups.append("".join(mf.LETTERS[v] for v in [*values, mf._check(values, group)]))
    return "-".join(groups)


def locked(data, code, salt=bytes(range(16))):
    out = io.BytesIO()
    writer = mf.Writer(out, code, salt)
    writer.write(data)
    writer.close()
    return out.getvalue()


def opened(raw, code):
    reader, out = mf.Reader(io.BytesIO(raw), code), b""
    while True:
        part = reader.read(300_000)
        out += part
        if len(part) < 300_000:
            assert reader.ended
            return out


class Parts(unittest.TestCase):
    """What Python brings along does what the standards say (checked on every system the app is built for)."""

    def test_scrypt(self):
        made = hashlib.scrypt(b"pleaseletmein", salt=b"SodiumChloride", n=16384, r=8, p=1, maxmem=1 << 26, dklen=64)
        self.assertEqual(made.hex(), "7023bdcb3afd7348461c06cd81fd38ebfda8fbba904f8e3ea9b543f6545da1f2"
                                     "d5432955613f0fcf62d49705242a9af9e61e85dc0d651e40dfcf017b45575887")

    def test_hmac(self):
        self.assertEqual(hmac.new(b"\x0b" * 20, b"Hi There", hashlib.sha256).hexdigest(),
                         "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7")

    def test_shake(self):
        self.assertEqual(hashlib.shake_256(b"").hexdigest(32), "46b9dd2b0ba88d13233b3feb743eeb243fcd52ea62b81b82b50c27646ed5762f")


class Code(unittest.TestCase):
    def test_new_ones_are_read(self):
        seen = {mf.new_code() for _ in range(200)}
        self.assertEqual(len(seen), 200)
        for code in seen:
            self.assertRegex(code, r"^([0-9A-HJKMNP-TV-Z]{5}-){4}[0-9A-HJKMNP-TV-Z]{5}$")
            self.assertEqual(len(mf.read_code(code)), 20)

    def test_however_it_is_typed(self):
        code = fixed_code()
        want = mf.read_code(code)
        loose = code.lower().replace("-", " ").replace("0", "o").replace("1", "l")
        self.assertEqual(mf.read_code("  " + loose + " "), want)

    def test_every_wrong_letter_and_every_swap_is_named(self):
        code = mf.new_code()
        for at, letter in enumerate(code):
            if letter == "-":
                continue
            for other in mf.LETTERS:
                if other != letter:
                    with self.assertRaisesRegex(mf.WrongCode, f"group {at // 6 + 1} "):
                        mf.read_code(code[:at] + other + code[at + 1:])
            if code[at + 1:at + 2] not in ("", "-", letter):
                with self.assertRaisesRegex(mf.WrongCode, f"group {at // 6 + 1} "):
                    mf.read_code(code[:at] + code[at + 1] + letter + code[at + 2:])

    def test_groups_in_another_order(self):
        parts = mf.new_code().split("-")
        with self.assertRaises(mf.WrongCode):
            mf.read_code("-".join([parts[1], parts[0], *parts[2:]]))

    def test_other_mistakes(self):
        for text, why in (("", "Type the code"), ("ABC", "This has 3"), ("U" * 25, "never a U"), (None, "Type the code")):
            with self.assertRaisesRegex(mf.WrongCode, why):
                mf.read_code(text)


class Lock(unittest.TestCase):
    def setUp(self):
        self.code = fixed_code()

    def test_there_and_back(self):
        for size in (0, 1, 1000, mf.PIECE - 1, mf.PIECE, mf.PIECE + 1, 2 * mf.PIECE, 2 * mf.PIECE + 7):
            data = hashlib.shake_256(b"x").digest(size)
            with self.subTest(size=size):
                raw = locked(data, self.code)
                self.assertEqual(opened(raw, self.code), data)
                self.assertEqual(len(raw), mf.HEAD + size + 36 * max(1, -(-size // mf.PIECE)))

    def test_nothing_readable_is_in_it(self):
        raw = locked(b"the word is zebrasecret " * 5000, self.code)
        self.assertNotIn(b"zebra", raw)
        self.assertNotIn(mf.read_code(self.code).encode(), raw)

    def test_a_frozen_file(self):
        """A file made today opens in every later JARVIS: if this fails, the format has changed and needs a new version."""
        self.assertEqual(hashlib.sha256(locked(b"JARVIS " * 200_000, self.code)).hexdigest(), FROZEN)

    def test_worked_out_by_hand(self):
        raw, salt = locked(b"hello", self.code), bytes(range(16))
        keys = hashlib.scrypt(mf.read_code(self.code).encode(), salt=salt, n=32768, r=8, p=1, maxmem=1 << 26, dklen=64)
        head = hmac.new(keys[32:], b"hdr" + b"JARVISMV\x01" + salt, "sha256").digest()
        body = bytes(a ^ b for a, b in zip(b"hello", hashlib.shake_256(keys[:32] + bytes(104) + b"enc" + bytes(8)).digest(5)))
        tag = hmac.new(keys[32:], b"chk" + head + bytes(8) + b"\x01" + struct.pack(">I", 5) + body, "sha256").digest()
        self.assertEqual(raw, b"JARVISMV\x01" + salt + head + struct.pack(">I", 5) + body + tag)

    def test_another_code(self):
        with self.assertRaises(mf.WrongCode):
            mf.Reader(io.BytesIO(locked(b"hello", self.code)), mf.new_code())

    def test_any_changed_bit(self):
        raw = locked(b"hello there", self.code)
        for at in range(len(raw)):
            broken = bytearray(raw)
            broken[at] ^= 1 << at % 8
            with self.subTest(at=at), self.assertRaises(mf.MoveError):
                opened(bytes(broken), self.code)

    def test_cut_off_anywhere(self):
        raw = locked(b"hello there", self.code)
        for size in range(len(raw)):
            with self.subTest(size=size), self.assertRaises(mf.MoveError):
                opened(raw[:size], self.code)

    def test_pieces_swapped_left_out_and_added(self):
        full = mf.PIECE + 36
        raw = locked(hashlib.shake_256(b"y").digest(3 * mf.PIECE + 10), self.code)
        head, a, b, c, last = raw[:57], raw[57:57 + full], raw[57 + full:57 + 2 * full], raw[57 + 2 * full:57 + 3 * full], raw[57 + 3 * full:]
        self.assertEqual(len(opened(head + a + b + c + last, self.code)), 3 * mf.PIECE + 10)
        other = locked(b"z" * 10, self.code, bytes(16))
        for name, bad in {"swapped": head + b + a + c + last, "left out": head + a + c + last, "twice": head + a + a + b + c + last, "end only": head + last,
                          "no end": head + a + b + c, "cut at a piece": head + a, "more": raw + b"\0", "more pieces": raw + last,
                          "another file's end": head + a + b + c + other[57:], "another file's start": other[:57] + a + b + c + last}.items():
            with self.subTest(name), self.assertRaises(mf.MoveError):
                opened(bad, self.code)

    def test_a_huge_length_is_not_believed(self):
        raw = bytearray(locked(b"hello", self.code))
        raw[57:61] = struct.pack(">I", 0xFFFFFFFF)

        class Watched(io.BytesIO):
            most = 0

            def read(self, size=-1):
                Watched.most = max(Watched.most, size)
                return super().read(size)
        with self.assertRaises(mf.MoveError):
            mf.Reader(Watched(bytes(raw)), self.code).read(5)
        self.assertLessEqual(Watched.most, mf.PIECE)

    def test_something_else(self):
        for raw in (b"", b"PK\x03\x04" + bytes(100), b"JARVIS"):
            with self.assertRaisesRegex(mf.MoveError, "not a file JARVIS saved"):
                mf.Reader(io.BytesIO(raw), self.code)
        newer = bytearray(locked(b"", self.code))
        newer[8] = 2
        with self.assertRaisesRegex(mf.MoveError, "newer JARVIS"):
            mf.Reader(io.BytesIO(bytes(newer)), self.code)


FROZEN = "70fcda462b770ef63515fe571e516830a39ffc77e4ba7846895d2e016d4799f4"


if __name__ == "__main__":
    unittest.main()
