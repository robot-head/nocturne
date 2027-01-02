"""Probe the compiled ANS driver with a temporary Oxbow file and a scripted ASC."""
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
import unittest

import ans
import dart
from ans import BLOCK, CREATE, FLUSH, PAGE, READ, WRITE
import oxbow


class Probe(ans.FileBoard):
    fault = None
    reset_ok = fence_ok = True

    def __init__(self, fd):
        super().__init__(fd)
        self.log = []
        self.posts = []

    def post(self, admin, tag, sqe, tcb):
        packet = super().post(admin, tag, sqe, tcb)
        self.log.append("post")
        lba, nlb = unpack_from("<QI", sqe, 40)
        self.posts.append((CREATE if admin else sqe[0], lba, nlb, tag))
        if self.fault == "timeout":
            return None
        if self.fault == "stale":
            self.actual = packet
            return packet[:14] + bytes([packet[14] ^ 1, 0])
        if self.fault == "tag":
            return pack("<12xHH", tag ^ 1, packet[14])
        if self.fault == "status":
            return pack("<12xHH", tag, packet[14] | 2)
        if self.fault == "reserved":
            return packet[:8] + b"oops" + packet[12:]
        if self.fault == "short":
            return packet[:-1]
        return packet

    def poll(self, admin):
        self.log.append("poll")
        return self.actual

    def reset(self, owner):
        self.log.append("reset")
        return super().reset(owner) if self.reset_ok else ((1, 8, 2), 0)

    def invalidate_tcb(self, tag):
        self.log.append("tcb")
        return 1 if self.fault == "tcb" else super().invalidate_tcb(tag)

    def head(self, admin, next_head):
        self.log.append("head")
        return super().head(admin, next_head)

    def invalidate(self, loan):
        self.log.append("fence")
        if not self.fence_ok:
            return loan.owner, loan.iova+4096, loan.cid
        return super().invalidate(loan)


class Storage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.core = oxbow.engine()

    def setUp(self):
        self.box, self.peer = ans.Mailbox(), ans.Coprocessor()
        wake = self.box.start(9, 2, 0x400000)
        self.peer.send(wake.low, wake.high)
        self.assertEqual(self.box.pump(self.peer).kind, ans.Kind.READY)
        self.assertEqual(len(self.peer.scratch), 3)
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.image = folder/"raw"
        oxbow.format_volume(self.image, core=self.core, blocks=91, volume=42)

    def mount(self):
        return ans.Volume(self.image, self.box, core=self.core, adapter=Probe, volume=42)

    def test_shared_stream(self):
        space = self.peer.space
        self.assertEqual(len(space.leases), 3)
        with ans.Volume(self.image, self.box, core=self.core, volume=42,
                        adapter=lambda fd: ans.FileBoard(fd, space=space)) as fs:
            queue = fs.queue
            self.assertEqual(space.owner, queue.owner)
            self.assertEqual(len(space.leases), 9)
            self.assertEqual(tuple(l.mode for l in queue.board.queues), (1, 2, 1, 2, 1, 1))
            fs.write("stream", b"through the DART")
            self.assertEqual(len(space.leases), 9)
            self.assertIsNone(queue.board.data)
            self.assertGreater(queue.cid, 1)
            self.assertIn((0x80, 0x102), space.bank.trace)
        self.assertEqual(len(space.leases), 3)
        self.assertEqual(self.box.pump(self.peer, stop=True).kind, ans.Kind.RETIRED)
        self.assertFalse(space.leases)
        self.assertFalse(space.bank.enabled)
        self.assertEqual(space.phase, dart.RETIRED)

    def test_direction(self):
        with self.mount() as fs:
            board = fs.queue.board
            for op, ok, denied in ((READ, dart.WRITE, dart.READ), (WRITE, dart.READ, dart.WRITE)):
                loan = ans.Loan(fs.queue.owner, 77, fs.queue.data, op, bytearray(PAGE))
                board.map(loan)
                self.assertTrue(board.space.access(board.data, loan.iova, PAGE, ok))
                with self.assertRaises(OSError):
                    board.space.access(board.data, loan.iova, 1, denied)
                board.invalidate(loan)
                self.assertIsNone(board.data)

    def test_flush_timeout_pins(self):
        class Stuck(Probe):
            stuck = False

            def invalidate(self, loan):
                if self.stuck:
                    self.space.bank.delay = 64
                return super().invalidate(loan)

        fs = ans.Volume(self.image, self.box, core=self.core, adapter=Stuck, volume=42)
        q = fs.queue
        board = q.board
        board.stuck = True
        with self.assertRaises(OSError):
            q.execute(READ, 42, 1)
        self.assertIsNotNone(q.loan)
        self.assertIs(q.loan, board.live)
        self.assertEqual(board.space.phase, dart.POISON)
        self.assertFalse(board.space.bank.enabled)
        self.assertIn(board.data.serial, board.space.leases)
        with self.assertRaises(OSError):
            fs.close()
        self.assertIs(q.loan, board.live)

    def test_roundtrip(self):
        raw = bytes(range(256))*97
        with self.mount() as fs:
            board = fs.queue.board
            board.posts.clear()
            self.assertEqual(fs.write("hello", raw), 2)
            self.assertEqual(fs.read("hello"), raw)
            self.assertEqual(fs.checkpoint(), 2)
            writes = [(op, lba, nlb) for op, lba, nlb, _ in board.posts if op != READ]
            self.assertEqual(writes, [(WRITE, 10, 3), (WRITE, 14, 2), (FLUSH, 0, 0),
                                      (WRITE, 2, 0), (FLUSH, 0, 0), (WRITE, 1, 0), (FLUSH, 0, 0)])
            self.assertIsNone(board.live)
            with self.assertRaises(BlockingIOError):
                oxbow.Volume(self.image, core=self.core)
        with self.assertRaises(OSError):
            fs.queue.execute(READ, 0, 1)
        with oxbow.Volume(self.image, core=self.core) as fs:
            self.assertEqual(fs.read("hello"), raw)
            fs.write("world", raw[::-1])
        with self.mount() as fs:
            self.assertEqual(fs.read("world"), raw[::-1])
            self.assertEqual(fs.generation, 3)
            self.assertEqual(fs._read(90), bytes(BLOCK))
            self.assertEqual(fs.queue.board.posts[-1][1:3], (88, 2))

    def test_background_wrap(self):
        with self.mount() as fs:
            for i in range(24):
                data = bytes([i+1])*(PAGE+i)
                fs.write("path", data)
                self.assertEqual(fs.read("path"), data)
            self.assertEqual(fs.checkpoint(), 25)
            self.assertGreater(fs.queue.board.io, 128)
        with oxbow.Volume(self.image, core=self.core) as fs:
            self.assertEqual(fs.read("path"), data)
            self.assertEqual(fs.generation, 25)

    def test_ranges(self):
        with self.mount() as fs:
            q = fs.queue
            for op, lba, count, body in ((READ, 0, 5, b""), (READ, 90, 2, b""),
                                         (READ, 1, 0, b""), (READ, -1, 1, b""),
                                         (WRITE, 0, 2, bytes(BLOCK)), (FLUSH, 1, 0, b""),
                                         (CREATE, 0, 0, b""), (9, 4, 1, b"")):
                with self.assertRaises(ValueError):
                    q.execute(op, lba, count, body)
            self.assertEqual(q.execute(READ, 90, 1), bytes(BLOCK))
            self.assertEqual(q.execute(FLUSH), b"")

    def test_grants(self):
        with self.image.open("rb") as image:
            for args in (dict(domain=0), dict(data=0x801000), dict(queues=0x400000),
                         dict(data=0x6fc000), dict(queues=0x9fc000), dict(data=1 << 36)):
                with self.assertRaises(ValueError):
                    ans.Queue(self.box, Probe(image.fileno()), 91, **args)
            board = Probe(image.fileno())
            board.boot_status = 0
            with self.assertRaises(ValueError):
                ans.Queue(self.box, board, 91)
            q = ans.Queue(self.box, Probe(image.fileno()), 91, writable=False)
            self.assertEqual(q.execute(READ, 89, 2), bytes(8192))
            with self.assertRaises(ValueError):
                q.execute(WRITE, 10, 1, bytes(BLOCK))
            with self.assertRaises(ValueError):
                q.execute(FLUSH)
            self.assertEqual(self.box.pump(self.peer, stop=True).kind, ans.Kind.RETIRED)
            self.assertFalse(self.peer.scratch)
            with self.assertRaises(OSError):
                q.execute(READ, 0, 1)
            with self.assertRaises(ValueError):
                ans.Queue(self.box, Probe(image.fileno()), 91)

    def test_faults(self):
        for fault in ("timeout", "tag", "reserved", "short", "tcb", "status"):
            with self.subTest(fault=fault), self.mount() as fs:
                q = fs.queue
                board = q.board
                board.log.clear()
                board.fault = fault
                with self.assertRaises(OSError):
                    fs.write("lost", bytes(PAGE))
                self.assertEqual(board.log[-2:], ["reset", "fence"])
                self.assertNotIn("head", board.log)
                self.assertIsNone(q.loan)
                self.assertIsNone(board.live)
                with self.assertRaises(OSError):
                    fs.write("second", b"x")
            with oxbow.Volume(self.image, core=self.core) as stable:
                self.assertEqual(stable.list(), [])
                self.assertEqual(stable.generation, 1)

    def test_stale(self):
        with self.mount() as fs:
            board = fs.queue.board
            board.log.clear()
            board.fault = "stale"
            self.assertEqual(fs.queue.execute(READ, 42, 4), bytes(PAGE))
            self.assertEqual(board.log, ["post", "poll", "tcb", "head", "fence"])

    def test_failed_drain(self):
        with self.mount() as fs:
            q = fs.queue
            board = q.board
            board.log.clear()
            board.reset_ok = board.fence_ok = False
            board.fault = "timeout"
            with self.assertRaises(OSError):
                q.execute(READ, 42, 4)
            self.assertEqual(board.log, ["post", "reset"])
            self.assertIsNotNone(q.loan)
            self.assertIs(q.loan, board.live)
            board.reset_ok = True
            self.assertFalse(q.recover())
            self.assertIs(q.loan, board.live)
            self.assertEqual(board.log[-2:], ["reset", "fence"])
            board.fence_ok = True
            self.assertTrue(q.recover())
            self.assertEqual(board.log[-1], "fence")
            self.assertIsNone(q.loan)
            self.assertFalse(q.recover())
            with self.assertRaises(OSError):
                q.execute(READ, 42, 4)


if __name__ == "__main__":
    unittest.main(verbosity=2)
