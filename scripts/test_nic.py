"""Exercise real Vesper VirtIO queues with independent device completions."""
import struct
import unittest

from broker_wire import Message, FETCH, NEXT, OK
import local_library
import nic


class Queue(unittest.TestCase):
    base = 0x80040000
    url = b"https://example.invalid/"
    seq = 0x10002
    query = FETCH | len(url) << 16

    @classmethod
    def setUpClass(cls):
        cls.engine = local_library.load("drivers/nic", "nic", nic.EXPORTS,
                                        ("drivers/transport", "drivers/broker", "drivers", "nucleus"))

    def setUp(self):
        self.rx = bytearray(b"x"*4096)
        self.tx = bytearray(b"x"*4096)
        self.answer = bytearray(b"x"*1024)

    def begin(self, base=base, seq=seq, query=query):
        return self.engine.call("prepare", self.rx, self.tx, self.url, seq, query, base)

    def finish(self, query=query, serial=seq):
        return self.engine.call("collect", bytes(self.rx), bytes(self.tx), self.answer, serial, query)

    def complete(self, reply):
        packet = reply.packet()
        self.rx[1036:1036+len(packet)] = packet
        for ring, size in ((self.rx, len(packet)+12), (self.tx, 0)):
            struct.pack_into("<HHII", ring, 512, 0, 1, 0, size)

    def test_pages(self):
        outbound = Message(self.seq, FETCH, body=self.url).packet()
        self.assertEqual(self.begin(), 12+len(outbound))
        for i, ring, length, flags in ((0, self.rx, 1100, 2), (1, self.tx, len(outbound)+12, 0)):
            expected = bytearray(4096)
            struct.pack_into("<QIHH", expected, 0, self.base+i*4096+1024, length, flags, 0)
            struct.pack_into("<HH", expected, 256, 1, 1)
            if i:
                expected[1036:1036+len(outbound)] = outbound
            self.assertEqual(ring, expected)
        for addr in (0, 1, self.base+64, 0xfffff000, 0x100000000, 2**64-1):
            self.assertEqual(self.begin(addr), 0)
        self.assertEqual(self.begin(seq=0), 0)
        self.assertEqual(self.begin(query=self.query | OK << 8), 0)
        self.assertEqual(self.begin(query=self.query + (1 << 16)), 0)
        self.assertRaises(ValueError, self.engine.call, "prepare", self.rx, self.rx,
                          self.url, self.seq, self.query, self.base)

    def test_reply(self):
        self.begin()
        self.assertEqual(self.finish(), 0)
        self.complete(Message(self.seq, FETCH, OK, b"day", 0, 3))
        for ring, offset in ((self.rx, 514), (self.rx, 516), (self.rx, 520), (self.rx, 523),
                             (self.tx, 514), (self.tx, 516), (self.tx, 520), (self.rx, 1024),
                             (self.rx, 1033), (self.rx, 1035), (self.rx, 1102)):
            with self.subTest(offset=offset, rx=ring is self.rx):
                ring[offset] ^= 2
                self.assertEqual(self.finish(), 0)
                ring[offset] ^= 2
        self.assertEqual(self.finish(serial=self.seq+1), 0)
        self.assertEqual(self.finish(query=1), 0)
        self.assertEqual(self.answer, b"x"*1024)
        self.assertEqual(self.finish(), FETCH | OK << 8 | 3 << 16 | 3 << 48)
        self.assertEqual(self.answer, b"day"+bytes(1021))

    def test_continuation(self):
        self.begin()
        message = Message(self.seq, NEXT, OK, b"!"*1024, 1024, 3072)
        self.complete(message)
        query = NEXT | 1024 << 32 | 3072 << 48
        self.assertFalse(self.finish(query=query+2**48))
        self.assertFalse(self.finish(query=query+(1024 << 32)))
        self.assertEqual(self.finish(query=query), query | OK << 8 | 1024 << 16)
        self.assertEqual(self.answer, message.body)

    def test_pci(self):
        # 00:06.0 network function, vendor capabilities in BAR4.
        fields = [0]*64
        fields[0], fields[1], fields[2] = 0x10411af4, 0x100000, 0x02000001
        fields[8], fields[13] = 12, 0x70
        fields[16:20] = [0x01100009, 4, 0, 4096]
        fields[20:24] = [0x03104009, 4, 4096, 4096]
        fields[24:28] = [0x04105009, 4, 8192, 4096]
        fields[28:33] = [0x02146009, 4, 12288, 4096, 4]

        def bind():
            return self.engine.call("bind", struct.pack("<64Q", *fields))

        self.assertEqual(bind(), 0xe0010000)
        for slot, value in ((0, 0x10421af4), (2, 0x01000001), (8, 0), (13, 255),
                            (28, 0x02147009), (29, 2), (30, 8192), (32, 0)):
            saved, fields[slot] = fields[slot], value
            self.assertEqual(bind(), 0)
            fields[slot] = saved


if __name__ == "__main__":
    unittest.main(verbosity=2)
