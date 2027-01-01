from random import Random
import unittest

from blake3 import blake3

from chronicle import (ADDRESS, GRANT, HANDLE, HEADER, MAX_TICKS, PEER, SPACE, WIRE, Cursor, Diverged,
                       Op, Record, Replay, Trace, reader)

SOURCE = b"test result capsule timeline"


def run(journal, callback):
    def boundary(op, capsule, site, arg, result=b""):
        return journal.call(op, capsule, site, arg, lambda: callback(op, result))

    boundary(Op.GRANT, 1, 0, GRANT.pack(1, 0, 7))
    boundary(Op.GRANT, 2, 2, GRANT.pack(3, 1, 3))
    tick = boundary(Op.TIMER, 1, 3, b"clock", b"\x07")
    boundary(Op.WRITE, 2, 4, ADDRESS.pack(10)+b"abcd")
    boundary(Op.DMA, 2, 5, ADDRESS.pack(11)+tick, b"42")
    state = boundary(Op.MMIO, 1, 6, b"status", b"\x1a")
    boundary(Op.MESSAGE, 1, 6, PEER.pack(3)+tick, b"reply")
    boundary(Op.CXL, 1, 7, PEER.pack(2)+state, b"ack")
    boundary(Op.REVOKE, 1, 8, HANDLE.pack(1))
    value = boundary(Op.SYSCALL, 1, 9, b"read", b"41")
    boundary(Op.ASSERT, 1, 10, bytes((value == b"42",))+b"answer")
    return value


class Chronicle(unittest.TestCase):
    def setUp(self):
        rec = Record(SOURCE)
        self.log = []
        self.assertEqual(run(rec, lambda op, data: self.log.append(op) or data), b"41")
        self.data, self.root = rec.seal()
        self.trace = Trace.load(SOURCE, self.data, self.root)

    def test_replay(self):
        self.assertEqual(len(self.log), 11)
        player = Replay(self.trace)
        self.assertEqual(run(player, lambda *_: self.fail("live effect on replay")), b"41")
        player.finish()
        with self.assertRaises(Diverged):
            player.call(Op.TIMER, 1, 3, b"clock")
        player = Replay(self.trace)
        with self.assertRaises(Diverged):
            player.finish()
        with self.assertRaises(Diverged):
            player.call(Op.GRANT, 2, 0, GRANT.pack(1, 0, 7))
        with self.assertRaises(Diverged):
            player.call(Op.GRANT, 1, 0, GRANT.pack(1, 0, 7))
        fault, = self.trace.assertions()
        self.assertEqual((fault.tick, fault.site), (11, 10))
        self.assertEqual(WIRE.size, 16)

    def test_reverse(self):
        c = Cursor(self.trace)
        self.assertEqual(c.move(11).frame(2, 10, 4).memory, b"a42d")
        with self.assertRaises(ValueError):
            c.frame(2, handle=3)
        self.assertEqual(c.move(8).frame(2, handle=3).lineage, (3, 1))
        self.assertEqual(c.frame(1).peer, 2)
        self.assertEqual(c.move(7).frame(1).peer, 3)
        self.assertIsNone(c.move(6).frame(1).peer)
        self.assertEqual(c.move(4).frame(2, 10, 4).memory, b"abcd")
        self.assertEqual(c.frame(1, 10, 4).memory, bytes(4))
        self.assertEqual(c.move(3).frame(2, 10, 4).memory, bytes(4))
        with self.assertRaises(ValueError):
            c.move(1).frame(2, handle=3)
        self.assertIsNone(c.move(0).frame(1).event)
        self.assertEqual(c.move(11).frame(1).event.op, Op.ASSERT)
        for at in (-1, 12, True):
            with self.assertRaises(ValueError):
                c.move(at)

    def test_wire(self):
        h = HEADER.size
        for altered in (self.data[:h], self.data[:-1], self.data+b"!", self.data[:h]+self.data[h+16:],
                        self.data[:h]+self.data[h+16:h+32]+self.data[h:h+16]+self.data[h+32:],
                        self.data[:h+8]+bytes(2)+self.data[h+10:],
                        self.data[:-1]+bytes([self.data[-1]^1])):
            for root in (self.root, blake3(altered).digest()):
                with self.assertRaises(ValueError):
                    Trace.load(SOURCE, altered, root)
        with self.assertRaises(ValueError):
            Trace.load(SOURCE+b"!", self.data, self.root)
        log = self.data[h:h+32]
        words = bytearray(b"*"*32)
        self.assertEqual(reader().call("index", log[:16]*2, words), 0)
        self.assertEqual(words, b"*"*32)
        self.assertEqual(reader().call("index", log, words), 2)

    def test_sparse(self):
        rec = Record(SOURCE)
        rng = Random(42)
        states = [bytes(256)]
        base = SPACE-256
        for _ in range(512):
            start = rng.randrange(255)
            payload = rng.randbytes(rng.randrange(1, 257-start))
            rec.call(Op.WRITE, 9, 0, ADDRESS.pack(base+start)+payload, lambda: b"")
            states.append(states[-1][:start]+payload+states[-1][start+len(payload):])
        cursor = Cursor(Trace.load(SOURCE, *rec.seal()))
        for _ in range(200):
            tick = rng.randrange(len(states))
            self.assertEqual(cursor.move(tick).frame(9, base, 256).memory, states[tick])

    def test_bounds(self):
        self.assertEqual(MAX_TICKS, 65536)
        for op, payload, reply in ((Op.GRANT, GRANT.pack(1, 0, 0), b""),
                                  (Op.REVOKE, HANDLE.pack(1), b""),
                                  (Op.WRITE, ADDRESS.pack(SPACE-1)+b"ab", b""),
                                  (Op.ASSERT, b"", b""), (Op.ASSERT, b"\1", b"unexpected"),
                                  (Op.CXL, PEER.pack(1), b"payload")):
            rec = Record(SOURCE)
            with self.assertRaises(ValueError):
                rec.call(op, 1, 2, payload, lambda: reply)
        rec = Record(SOURCE)
        rec.call(Op.GRANT, 1, 0, GRANT.pack(1, 0, 3), lambda: b"")
        with self.assertRaises(ValueError):
            rec.call(Op.GRANT, 1, 0, GRANT.pack(2, 1, 4), lambda: b"")
        with self.assertRaises(ValueError):
            rec.seal()


if __name__ == "__main__":
    unittest.main(verbosity=2)
