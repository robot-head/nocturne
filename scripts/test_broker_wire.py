"""Independent Ethernet, IP, UDP and broker message fixtures."""
from dataclasses import replace
import struct
import unittest

from broker_wire import (Message, CHUNK, HEADER, INSPECT, FETCH, NEXT,
                         OK, DENIED, LIMIT, UNAVAILABLE, codec)


def check(data):
    if len(data) & 1:
        data += b"\0"
    value = sum(word for word, in struct.iter_unpack(">H", data))
    while value > 65535:
        value = (value & 65535)+(value >> 16)
    return 65535-value


def fixture(m):
    local = bytes.fromhex("5254004e4301"), bytes([192, 0, 2, 1]), 62001
    peer = bytes.fromhex("5254004e4302"), bytes([192, 0, 2, 2]), 62002
    (src, ip, sport), (dst, remote, dport) = (peer, local) if m.status else (local, peer)
    content = struct.pack(">4sIBBHHH6x", b"NBR1", m.serial, m.kind, m.status, len(m.body),
                          m.offset, m.total)+m.body
    n = 8+len(content)
    datagram = struct.pack(">HHHH", sport, dport, n, 0)
    pseudo = ip+remote+struct.pack(">HH", 17, n)
    checksum = check(pseudo+datagram+content) or 65535
    segment = datagram[:6]+struct.pack(">H", checksum)+content
    head = struct.pack(">HHHHHH", 0x4500, 20+n, m.serial & 65535, 0x4000, 0x4011, 0)+ip+remote
    head = head[:10]+struct.pack(">H", check(head))+head[12:]
    return dst+src+b"\x08\x00"+head+segment


class Wire(unittest.TestCase):
    def match(self, m):
        frame = m.packet()
        self.assertEqual(frame, fixture(m))
        self.assertEqual(m, Message.read(frame, expected=m.serial, reply=bool(m.status)))

    def test_fixtures(self):
        self.match(Message(1, INSPECT))
        self.match(Message(0xffffffff, INSPECT, OK, b"http://127.0.0.1", 0, 16))
        for n in range(1, 257):
            self.match(Message(n+65535, FETCH, body=bytes(range(n))))
        for n in (0, 1, 2, 3, 4, 17, 511, 1023, 1024, 1025, 2048, 3075, 4096):
            data = bytes(i % 251 for i in range(n))
            for start in range(0, max(n, 1), CHUNK):
                kind = NEXT if start else FETCH
                if start:
                    self.match(Message(7, kind, offset=start, total=n))
                self.match(Message(7, kind, OK, data[start:start+CHUNK], start, n))
        for k in (INSPECT, FETCH, NEXT):
            for s in (DENIED, LIMIT, UNAVAILABLE):
                self.match(Message(2, k, s))

    def test_zero_checksum(self):
        # IPv4 UDP encodes a computed zero as 0xffff. A zero field would
        # opt out of integrity checking and is invalid on this link.
        m = Message(55, FETCH, body=b"\0\0")
        raw = fixture(m)
        m = replace(m, body=raw[40:42])
        self.assertEqual(fixture(m)[40:42], b"\xff\xff")
        self.match(m)
        self.assertRaises(ValueError, Message.read, m.packet()[:40]+b"\0\0"+m.packet()[42:])

    def test_bounds(self):
        base = Message(9, FETCH, body=b"guest")
        raw = base.packet()
        for i in range(len(raw)):
            self.assertRaises(ValueError, Message.read, raw[:i])
            for bit in range(8):
                changed = raw[:i]+bytes([raw[i] ^ (1 << bit)])+raw[i+1:]
                self.assertRaises(ValueError, Message.read, changed)
        for changed in (raw+b"\0", bytes(HEADER+CHUNK+1), raw[12:]):
            self.assertRaises(ValueError, Message.read, changed)
        self.assertRaises(ValueError, Message.read, raw, reply=True)
        self.assertRaises(ValueError, Message.read, raw, expected=8)
        for option in (dict(kind=0), dict(status=5), dict(serial=0), dict(serial=1 << 32),
                       dict(kind=4), dict(body=b""), dict(body=b"x"*257), dict(total=5),
                       dict(status=OK, total=4100), dict(status=OK, offset=1, total=6),
                       dict(status=UNAVAILABLE), dict(status=OK, total=6),
                       dict(kind=NEXT, status=OK, offset=512, total=517)):
            m = replace(base, **option)
            self.assertRaises(ValueError, m.packet)
            if m.serial < 1 << 32:
                self.assertRaises(ValueError, Message.read, fixture(m), reply=bool(m.status))
        for offset in (0, 1, 512, 2049, 4096):
            self.assertRaises(ValueError, Message(42, NEXT, offset=offset, total=4096).packet)
        for dest in (bytearray(), bytearray(63), bytearray(68)):
            before = dest[:]
            self.assertEqual(codec().call("encode", dest, b"guest", 9, FETCH | 5 << 16), 0)
            self.assertEqual(dest, before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
