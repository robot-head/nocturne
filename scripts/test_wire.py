import random
import unittest

import conduit as c
from prism_schema import CliDiag, MAX_WORD
from prism_wire import (canonical_json, engine, envelope, hexadecimal, inspect, legacy, patch,
                        read_word)


class Wire(unittest.TestCase):
    def test_words(self):
        rng = random.Random(147)
        raw = bytes(range(31))
        for little in (False, True):
            for width in (1, 2, 4, 8):
                for offset in (0, 1, 13, len(raw)-width):
                    value = rng.randrange(1 << (width*8))
                    args = dict(little=little, width=width, offset=offset, value=value)
                    actual = patch(raw, args)
                    self.assertEqual(actual, raw[:offset]+value.to_bytes(
                        width, "little" if little else "big")+raw[offset+width:])
                    self.assertEqual(read_word(actual, args)["value"], value)
        self.assertEqual(read_word(b"\xff"*8, dict(width=8))["value"], MAX_WORD)
        for offset, width, value in ((MAX_WORD, 1, 0), (0, 0, 3), (2, 5, 1), (0, 1, 256),
                                     (24, 8, 0), (3, 4, 1 << 32)):
            buf = bytearray(raw)
            self.assertEqual(engine().call("patch", buf, offset, width, 1, value), 0)
            self.assertEqual(buf, raw)

    def test_hex(self):
        for raw in (b"", bytes(range(256)), b"\x01"*1048591):
            self.assertEqual(hexadecimal(raw), raw.hex().encode())
            self.assertEqual(hexadecimal(hexadecimal(raw).upper()+b"\r\n", True), raw)
        with self.assertRaises(CliDiag) as exc:
            hexadecimal(b"001122G0", True)
        self.assertEqual(exc.exception.at, 6)
        dst = bytearray(b"aaa")
        self.assertEqual(engine().call("hexadecimal", b"1122.3", 1, dst), 6)
        self.assertEqual(dst, b"aaa")

    def test_frames(self):
        packet = envelope(c.TABLE, c.tiled([1, 2], [(21, 21)]), rows=1, schema=55)
        self.assertEqual(inspect(packet)["rows"], 1)
        for bad in (packet[:-1], packet+b"\0", b"?" + packet[1:], b"not a frame"):
            with self.assertRaises(CliDiag):
                inspect(bad)
        with self.assertRaises(CliDiag):
            inspect(packet, 54)
        with self.assertRaises(CliDiag):
            envelope(c.TEXT, b"\x1b[2J")

    def test_legacy_and_json(self):
        data = b"x"*(c.MAX_BYTES-2)+"🌙".encode()
        self.assertEqual(b"".join(legacy(data)), data)
        for bad in (b"\xff", b"\x1b", b"\x00", b"\xc0\x80", b"\xe2\x80\xae"):
            with self.assertRaises(CliDiag) as exc:
                list(legacy("π".encode()+bad))
            self.assertEqual(exc.exception.at, 2)
        self.assertEqual(canonical_json(b'{"b":2,"a":1}'), b'{"a":1,"b":2}\n')
        for bad in (b'{"a":1,"a":2}', b"NaN", b"1e99999", b"\xff", b"[x]"):
            with self.assertRaises(CliDiag):
                canonical_json(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)
