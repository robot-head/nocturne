"""Compare the guest Folio leaf with an independent scalar-string editor."""
from random import Random
import struct
import unittest

from local_library import load

HEADER = struct.Struct("<4sBBHHHHHQ")


class Model:
    def __init__(self, text):
        self.text, self.point, self.goal = text, len(text), None
        self.applied, self.future = [], []
        self.revision = self.warning = 0

    def key(self, key):
        line = self.text.rfind("\n", 0, self.point)+1
        end = self.text.find("\n", self.point)
        if end == -1:
            end = len(self.text)
        self.warning = 0
        if key in ("\x0e", "\x10"):
            if key == "\x10":
                if line == 0:
                    return
                stop = line-1
                start = self.text.rfind("\n", 0, stop)+1
            else:
                if end == len(self.text):
                    return
                start = end+1
                stop = self.text.find("\n", start)
                if stop == -1:
                    stop = len(self.text)
            if self.goal is None:
                self.goal = self.point-line
            self.point = min(start+self.goal, stop)
            return
        self.goal = None
        if key in ("\x01", "\x05", "\x02", "\x06"):
            self.point = {"\x01": line, "\x05": end, "\x02": max(0, self.point-1),
                          "\x06": min(len(self.text), self.point+1)}[key]
            return
        if key in ("\x1a", "\x19"):
            undo = key == "\x1a"
            src, dst = (self.applied, self.future) if undo else (self.future, self.applied)
            if src:
                change = src.pop()
                dst.append(change)
                self.text, self.point = change[0 if undo else 1]
                self.revision += 1
            else:
                self.warning = 3
            return
        if key == "\x0c":
            return
        before = self.text, self.point
        if key in ("\b", "\x18"):
            offset = self.point-int(key == "\b")
            if not 0 <= offset < len(self.text):
                return
            self.text, self.point = self.text[:offset]+self.text[offset+1:], offset
        else:
            if len(self.text.encode())+len(key.encode()) > 4096:
                self.warning = 1
                return
            self.text = self.text[:self.point]+key+self.text[self.point:]
            self.point += 1
        self.applied.append((before, (self.text, self.point)))
        self.applied = self.applied[-128:]
        self.future.clear()
        self.revision += 1

    def expected(self):
        raw = self.text.encode()
        prefix = self.text[:self.point]
        header = HEADER.pack(b"NFE1", 5, self.warning, len(raw), len(prefix.encode()),
                             len(self.applied), len(self.future), 0, self.revision)
        coordinates = (prefix.count("\n")+1 | (len(prefix.rpartition("\n")[2])+1) << 16
                       | (self.text.count("\n")+1) << 32)
        return header+raw, coordinates


class Editor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = load("tests/folio-page", "pagetest",
                        {"main": (), "simulate": ("bytes", "bytes", "buffer"), "validate": ("bytes",)},
                        ("folio/page", "folio/metrics"))

    def simulate(self, text, keys, size=4120):
        out = bytearray(b"\xaa"*size)
        length = self.core.call("simulate", text, keys, out)
        self.assertEqual(out[length:], b"\xaa"*(size-length))
        return bytes(out[:length])

    def check(self, text, keys):
        model = Model(text)
        for key in keys:
            model.key(key)
        expected, position = model.expected()
        generated = self.simulate(text.encode(), keys.encode())
        self.assertEqual(generated, expected)
        self.assertEqual(self.core.call("validate", generated), position)

    def test_random_edits(self):
        rng = Random(4271)
        choices = "xyá🌗λ漢\u0301\n\t\r\x01\x02\x05\x06\b\x18\x0e\x10\x19\x1a\x0c"
        for _ in range(250):
            text = rng.choice(("", "夜\nalpha\n\nβγδ", "x\nλ"*10))
            keys = "".join(rng.choices(choices, k=rng.randrange(500))).replace("\r", "\n")
            self.check(text, keys)

    def test_limits(self):
        self.check("a"*4096, "🌙")
        self.check("λ"*2048, "\x01\x18z🌗\x1a\x1a\x19")
        self.check("x"*4095, "\x01!y")
        self.check("☀", "λ"*300+"\x1a"*129)
        self.check("", "b"*130+"\x1a"*128+"\x19"*128)
        self.check("", "\n"*4096)
        self.assertEqual(self.simulate(b"a"*4097, b""), b"")
        self.assertEqual(self.simulate(b"abc", b"", 26), b"")
        self.assertEqual(self.simulate(b"\xed\xa0\x80", b""), b"")
        self.assertEqual(self.simulate(b"", b"\r"), self.simulate(b"", b"\n"))
        self.assertEqual(self.simulate(b"", b"x\x0fy"), self.simulate(b"", b"x"))

    def test_wire(self):
        packet = self.simulate("🌙".encode(), b"")
        for candidate in (packet[:-1], packet+b"x", packet[:24]):
            self.assertEqual(self.core.call("validate", candidate), 0)
        for at, bad in ((0, 0), (4, 6), (5, 4), (6, 5), (8, 3), (8, 5),
                        (10, 1), (12, 129), (14, 1), (24, 0xff)):
            changed = bytearray(packet)
            changed[at] = bad
            self.assertEqual(self.core.call("validate", bytes(changed)), 0)
        closing = self.simulate(b"secret", b"more\x03")
        self.assertEqual(closing, b"NFE1\x06"+bytes(19))
        self.assertEqual(self.core.call("validate", closing), 1)
        for i in range(len(closing)):
            bad = bytearray(closing)
            bad[i] ^= 128
            self.assertEqual(self.core.call("validate", bytes(bad)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
