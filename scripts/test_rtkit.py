"""Exercise scripted ASC messages against the compiled RTKit state machine."""
from collections import deque
from struct import pack
import unittest

from rtkit import Action, Event, Kind, Mailbox, REGION, WAKE, engine

BASE = 0x400000
DONE = 1 << 51


def msg(tag, data=0):
    return tag << 52 | data


HELLO = msg(1, 11 | 15 << 16)
ON = msg(7, 0x20)
AP = msg(11, 0x20)


class Board:
    def __init__(self, incoming):
        self.queue = deque(incoming)
        self.sent, self.calls, self.views = [], [], {}

    def send(self, low, high):
        self.sent.append((low, high))

    def receive(self):
        return self.queue.popleft() if self.queue else None

    def map_zeroed(self, stream, epoch, base, size):
        self.calls.append(("map", epoch, stream, base, size))
        self.views[base] = bytearray(size)
        return epoch, base, size

    def reset(self, stream, epoch, base):
        self.calls.append(("reset", epoch, stream, base))
        return epoch, stream, base

    def invalidate(self, stream, epoch, base, size):
        self.calls.append(("fence", epoch, stream, base, size))
        self.views.clear()
        return epoch, stream, base


class Handshake(unittest.TestCase):
    def setUp(self):
        self.box = Mailbox()

    def start(self, endpoint=0):
        self.assertEqual(self.box.start(9, 3, BASE, endpoint), Action(Kind.SEND, WAKE, 0))

    def test_interleaved(self):
        syslog = msg(5, 2)
        report = msg(12, 0x1234)
        board = Board([(HELLO, 0), (msg(8, 0x11f), 0), (msg(8, DONE | 1 << 32 | 2), 0),
                       (msg(1, 3 << 44), 1), (msg(8, 128 << 24 | 3), 2),
                       (msg(1, 5 << 44), 2), (syslog, 2), (msg(1, 1 << 44), 4),
                       (report, 4), (ON, 0), (AP, 0), (0xdeadbeef, 33)])
        self.start(33)
        result = self.box.pump(board)
        self.assertEqual(result, Action(Kind.READY, 33 << 48 | 0xb0c << 32 | 0x17, 9))
        self.assertEqual(self.box.ready, result.low)
        self.assertEqual(board.sent[:3], [(msg(2, 0xc000c), 0), (msg(8, 1), 0),
                                         (msg(8, DONE | 1 << 32), 0)])
        self.assertEqual(board.sent[3:6], [(msg(5, i << 32 | 2), 0) for i in (1, 2, 4)])
        self.assertEqual(board.sent[6:], [(msg(1, 3 << 44 | BASE), 1),
                                         (msg(1, 5 << 44 | BASE+0x100000), 2),
                                         (syslog, 2), (msg(1, 1 << 44 | BASE+0x200000), 4),
                                         (report, 4), (AP, 0), (msg(5, 33 << 32 | 2), 0)])
        self.assertEqual(board.views, {BASE: bytes(16384), BASE+0x100000: bytes(32768),
                                       BASE+0x200000: bytes(16384)})
        self.assertEqual(self.box.pump(board, budget=1), Action(Kind.APPLICATION, 0xdeadbeef, 33))
        self.assertEqual(self.box.recover(board).kind, Kind.REJECT)
        board.queue.extend([(msg(11, 0x10), 0), (msg(7, 0x10), 0)])
        self.assertEqual(self.box.pump(board, stop=True), Action(Kind.RETIRED, BASE, REGION))
        self.assertEqual(board.calls[-1], ("fence", 9, 3, BASE, REGION))
        self.assertFalse(board.views or self.box.ready)
        with self.assertRaises(ValueError):
            self.box.start(9, 3, BASE)
        self.assertEqual(self.box.start(10, 3, BASE).kind, Kind.SEND)

    def test_grants(self):
        for grant in ((0, 3, BASE), (9, 256, BASE), (9, 3, BASE+4096), (9, 3, 1 << 36),
                      (9, 3, BASE, 1), (9, 3, BASE, 256)):
            with self.assertRaises(ValueError):
                self.box.start(*grant)
        self.start()
        with self.assertRaises(ValueError):
            self.box.start(10, 3, BASE)
        self.assertEqual(self.box.step(Event.RX, HELLO, epoch=8).kind, Kind.REJECT)
        self.assertEqual(self.box.step(Event.RX, msg(1, 0xb000a)), Action(Kind.SEND, msg(2, 0xb000b)))

    def test_deferred_map(self):
        self.start()
        for cmd in (HELLO, msg(8, DONE | 2)):
            self.assertEqual(self.box.step(Event.RX, cmd).kind, Kind.SEND)
        self.assertEqual(self.box.step(Event.NEXT).kind, Kind.SEND)
        request = msg(1, 2 << 44)
        self.assertEqual(self.box.step(Event.RX, request, 1), Action(Kind.MAP, BASE, 16384))
        self.assertEqual(self.box.step(Event.RX, ON).kind, Kind.REJECT)
        self.assertEqual(self.box.step(Event.MAPPED, BASE, 8192).kind, Kind.REJECT)
        self.assertEqual(self.box.step(Event.MAPPED, BASE, 16384, epoch=8).kind, Kind.REJECT)
        self.assertEqual(self.box.step(Event.MAPPED, BASE, 16384), Action(Kind.SEND, request | BASE, 1))
        self.assertEqual(self.box.step(Event.RX, request, 1).kind, Kind.RESET)
        self.assertEqual(self.box.step(Event.FENCE_DONE, 3, BASE).kind, Kind.REJECT)
        self.assertEqual(self.box.step(Event.RESET_DONE, 2, BASE).kind, Kind.REJECT)
        self.assertEqual(self.box.step(Event.RESET_DONE, 3, BASE).kind, Kind.INVALIDATE)
        self.assertEqual(self.box.step(Event.FENCE_DONE, 3, BASE, epoch=8).kind, Kind.REJECT)
        board = Board([])
        self.assertEqual(self.box.recover(board).kind, Kind.RETIRED)
        self.assertEqual(board.calls, [("fence", 9, 3, BASE, REGION)])
        self.assertEqual(self.box.recover(board).kind, Kind.REJECT)

    def test_bad_negotiation(self):
        bad = (((msg(1, 0x000a0001), 0),), ((msg(1, 0x000e000d), 0),),
               ((msg(1, 0x000b000c), 0),), ((HELLO, 2),), ((HELLO, 0), (HELLO, 0)),
               ((HELLO, 0), (msg(8, 1), 0), (msg(8, DONE | 0x16), 0)),
               ((HELLO, 0), (msg(8, DONE | 1 << 32), 0)),
               ((HELLO, 0), (msg(8, DONE | 1 << 42), 0)))
        for incoming in bad:
            self.box = Mailbox()
            self.start()
            board = Board(incoming)
            self.assertEqual(self.box.pump(board).kind, Kind.RESET)
            self.assertEqual(self.box.recover(board), Action(Kind.RETIRED, BASE, REGION))
            self.assertEqual(board.calls, [("reset", 9, 3, BASE), ("fence", 9, 3, BASE, REGION)])
        self.box = Mailbox()
        self.start(32)
        board = Board([(HELLO, 0), (msg(8, DONE | 1), 0)])
        self.assertEqual(self.box.pump(board).kind, Kind.RESET)

    def test_device_faults(self):
        # The page grant must come from the adapter. Endpoints cannot
        # supply an address, alias an earlier grant or enlarge a syslog.
        for messages in ([(msg(1, 1 << 44 | BASE), 1)], [(msg(1, 0), 4)],
                         [(msg(1, 1 << 44), 3)], [(msg(12), 4)],
                         [(msg(1, 1 << 44), 2), (msg(8, 400 << 24 | 20), 2)],
                         [(msg(1, 1 << 44), 2), (msg(8, 1 << 24 | 10), 2), (msg(5, 10), 2)],
                         [(msg(1, 1 << 44), 1), (msg(1, 1 << 44), 1)],
                         [(42, 35)], []):
            self.box = Mailbox()
            self.start()
            board = Board([(HELLO, 0), (msg(8, DONE | 0x16), 0), *messages])
            self.assertEqual(self.box.pump(board).kind, Kind.RESET)
            self.assertFalse(self.box.ready)
            with self.assertRaises(ValueError):
                self.box.start(10, 3, BASE)
            self.assertEqual(self.box.recover(board).kind, Kind.RETIRED)
            self.assertFalse(board.views)

    def test_companion(self):
        for ep in (0x21, 0x23, 0x37):
            box = Mailbox()
            box.start(9, 3, BASE, 32, companion=ep)
            mask = 1 | (1 << (ep-32))
            board = Board([(HELLO, 0), (msg(8, 1), 0), (msg(8, DONE | 1 << 32 | mask), 0),
                           (ON, 0), (AP, 0), (0x1234, ep), (0x9876, 32), (1, 35 if ep == 33 else 33)])
            self.assertEqual(box.pump(board), Action(Kind.READY, ep << 56 | 32 << 48 | 0xb0c << 32 | 1, 9))
            self.assertEqual(board.sent[-2:], [(msg(5, i << 32 | 2), 0) for i in (32, ep)])
            self.assertEqual(box.pump(board), Action(Kind.APPLICATION, 0x1234, ep))
            self.assertEqual(box.pump(board), Action(Kind.APPLICATION, 0x9876, 32))
            self.assertEqual(box.pump(board).kind, Kind.RESET)
        for mask in (1, 2, 4):
            box = Mailbox()
            box.start(9, 3, BASE, 32, companion=33)
            board = Board([(HELLO, 0), (msg(8, 1), 0), (msg(8, DONE | 1 << 32 | mask), 0)])
            self.assertEqual(box.pump(board).kind, Kind.RESET)
        for a, b in ((0, 35), (32, 0), (32, 32), (33, 32), (32, 256)):
            with self.assertRaises(ValueError):
                Mailbox().start(9, 3, BASE, a, companion=b)

    def test_receipt(self):
        value = pack("<IHBB", 0x17, 0xb0c, 32, 0)
        self.assertEqual(engine().call("receipt", value), int.from_bytes(value, "little"))
        for mask, version, app, pad in ((3, 0xb0d, 32, 0), (16, 0xb0c, 0, 0), (9, 0xb0c, 0, 0),
                                        (1, 0xb0b, 31, 0), (1, 0xb0c, 0, 1)):
            self.assertEqual(engine().call("receipt", pack("<IHBB", mask, version, app, pad)), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
