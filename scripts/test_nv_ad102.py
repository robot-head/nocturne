"""Independent R535 single-page layouts and a scripted AD102 channel."""
from functools import reduce
import json
from operator import xor
from pathlib import Path
from struct import pack, pack_into, unpack, unpack_from
from tempfile import TemporaryDirectory
import unittest

from astral_firmware import ADA, Bundle, Window
from astral_store import Store
from nv_ad102 import Channel, engine, prepare, words
import nv_model
from test_identity import invoke
from test_pcie import BASE, Port

WINDOW = Window(5, 9, 17, 0x200000, 16*4096)
HANDLES = (0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 1, 0x8000, 0x10000, 0x20000, 0x80000, 4096)
ARENA = 0x5_1000_2000
FRAME = 0x400000
FIFO, COPY, COMPUTE = 0xc56f, 0xc7b5, 0xc9c0
CLASSES = (FIFO, COPY, COMPUTE)


def seal(page):
    pack_into("<I", page, 32, 0)
    pack_into("<I", page, 32, reduce(xor, unpack("<1024I", page)))
    return bytes(page)


def rpc(serial, cls=0, *, request=False):
    raw = bytearray(4096)
    params = 360 if cls == FIFO else 0
    result = 0xffffffff if request else 0
    pack_into("<12I", raw, 32, 0, serial, 1, 0, 0x3000000, 0x43505256,
              64+params if cls else 32, 103 if cls else 0x1001, result, result, 0, 0)
    if cls:
        client, device, channel, compute, copy, space, engine_id, va, instance, userd, method, size = HANDLES
        handle = {FIFO: channel, COPY: copy, COMPUTE: compute}[cls]
        pack_into("<6I", raw, 80, client, device if cls == FIFO else channel, handle, cls, 0, params)
        if cls == FIFO:
            pack_into("<8xQII4xI96xI", raw, 112, va, 512, (1 << 22) | (1 << 7), space, engine_id)
            for i, fields in enumerate(((instance, 65536, 2, 1), (userd, 512, 2, 1),
                                        (instance, 512, 2, 1), (method, size, 1, 0))):
                pack_into("<QQII", raw, 256+24*i, *fields)
            pack_into("<I", raw, 356, 0x14)
    return seal(raw)


class Packets(unittest.TestCase):
    def test_envelopes(self):
        self.assertEqual(engine().call("initialized", rpc(0), 0), 0x1001)
        for serial, cls in enumerate(CLASSES):
            destination = bytearray(b"\xff"*4096)
            result = engine().call("request", words(*HANDLES), cls, serial, destination)
            self.assertEqual(result, 472 if cls == FIFO else 112)
            self.assertEqual(destination, rpc(serial, cls, request=True))
            answer = rpc(serial, cls)
            handle = engine().call("reply", words(*HANDLES), cls, serial, answer)
            self.assertEqual(handle, (0x23, 0x25, 0x24)[serial])
            self.assertEqual(engine().call("reply", words(*HANDLES), cls, serial, bytes(destination)), 0)
        # Stale, missing and corrupted fields, even with a fresh transport XOR.
        answer = rpc(91, FIFO)
        for index in (*range(0, 112, 4), 472, 4095):
            page = bytearray(answer)
            page[index] ^= 1
            if index != 32:
                page = seal(page)
            with self.subTest(index=index):
                self.assertEqual(engine().call("reply", words(*HANDLES), FIFO, 91, bytes(page)), 0)
        for data in (b"", answer[:112], answer[:-1], answer+b"\0"):
            self.assertEqual(engine().call("reply", words(*HANDLES), FIFO, 91, data), 0)

    def test_grants(self):
        wrong = [(0, 0), (1, HANDLES[3]), (3, 1 << 32), (5, 0xffffffff), (6, 256), (7, 1 << 40),
                 (8, 0x5f0000000), (8, 0x12000), (9, 0x1f000), (10, 1 << 39), (11, 4095)]
        dest = bytearray(b"\x73"*4096)
        for index, value in wrong:
            grant = list(HANDLES)
            grant[index] = value
            self.assertEqual(engine().call("request", words(*grant), FIFO, 0, dest), 0)
        for cls in (0xc8b5, 0, 0x1c56f):
            self.assertEqual(engine().call("request", words(*HANDLES), cls, 0, dest), 0)
        self.assertEqual(dest, b"\x73"*4096)

    def test_radix(self):
        grant = words(5, 9, 17, 0x200000, 0x800000)
        pages = tuple(0x200000+i*8192 for i in range(513))
        out = bytearray(b"\xff"*(4*4096))
        root = engine().call("radix3", grant, words(*pages), out)
        self.assertEqual(root, 0x9fc000)
        self.assertEqual(unpack("<2048Q", out), (root+4096,)+(0,)*511+(root+8192, root+12288)
                         +(0,)*510+pages+(0,)*511)
        before = bytes(out)
        for bad in (0, 0x1ff000, pages[-2], pages[-1]+1, root, 1 << 39):
            self.assertEqual(engine().call("radix3", grant, words(*pages[:-1], bad), out), 0)
        self.assertEqual(engine().call("radix3", grant, words(*pages[:-1]), out), 0)
        self.assertEqual(out, before)


class Board:
    fault = None
    reset_ok = fence_ok = True

    def __init__(self):
        self.pcie = Port()
        self.actions = []
        self.commands = []
        self.tail = 0
        self.ring = bytearray(4096)

    def bootstrap(self, plan, bar):
        assert self.pcie.remapped and self.pcie.read(4) & 7 == 6
        assert bar.wc_address(HANDLES[8], 65536) == BASE+HANDLES[8]
        assert bar.wc_address(HANDLES[9], 4096) == BASE+HANDLES[9]
        self.actions.append("start")
        self.plan = plan
        serial = 51
        witness = (5, 9, 17, 0x5f0000000, 0x600000000, int(self.fault != "wpr"), serial)
        return witness, rpc(serial)

    def exchange(self, i, cmd):
        self.commands.append(cmd)
        if self.fault == "integer":
            return 4096
        if self.fault == "timeout":
            return None
        return rpc((51 if self.fault == "stale" else 52)+i, CLASSES[i])

    def userd(self):
        current = 511 if self.fault == "busy" else self.tail
        return pack("<136xII368x", current, self.tail)

    def post(self, loan, push, first, entries, tail):
        self.actions.append("post")
        self.push = push
        self.ring[first*8:first*8+16] = entries
        self.last = first
        self.tail = tail
        self.stamp = loan.stamp
        self.polls = 0

    def completion(self):
        self.polls += 1
        if self.fault == "timeout":
            return None
        if self.fault == "get":
            return pack("<4I", self.tail+1, self.tail, self.stamp, self.stamp)
        if self.fault == "stamp":
            return pack("<4I", self.tail, self.tail, self.stamp, self.stamp+1)
        if self.fault == "short":
            return bytes(15)
        if self.fault == "stale" or self.polls == 1:
            return pack("<4I", self.last, self.tail, self.stamp-1, self.stamp-1)
        return pack("<4I", self.tail, self.tail, self.stamp, self.stamp)

    def reset(self, ack):
        self.actions.append("reset")
        if self.reset_ok is None:
            return None
        return ack if self.reset_ok else (ack[0], ack[1], ack[2]+1, *ack[3:])

    def invalidate(self, ack):
        self.actions.append("drain")
        if self.fence_ok is None:
            return None
        return ack if self.fence_ok else (*ack[:-1], ack[-1]+1)


class Session(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(cls.enterClassContext(TemporaryDirectory()))
        keys, public, source, store = (base/k for k in ("keys", "public", "source", "store"))
        keys.mkdir(mode=0o700)
        source.mkdir()
        for i, name in enumerate(ADA):
            (source/name).write_bytes(bytes([9+i])*4097)
        vault = ("prism", "--vault", keys, "vault", "--key=builder")
        invoke(*vault, "--action=create")
        public.write_bytes(invoke(*vault, "--action=public"))
        invoke("astral", "init", store, "--publisher", public, "--arch", "x86_64")
        package = invoke("astral", "firmware", "--source", source, "--target", "ad102",
                         "--vault", keys, "--key", "builder")
        root = json.loads(invoke("prism", "--store", store, "astral", "import", data=package))["root"]
        cls.bundle = Bundle(cls.enterClassContext(Store(store)), root, "ad102")

    def open(self):
        board = Board()
        channel = Channel(board, WINDOW, HANDLES, ARENA, FRAME)
        channel.start(self.bundle)
        return board, channel

    def test_driver_model(self):
        work = []
        board = nv_model.Board(5, 9, 17, consume_tile=work.append)
        channel = board.channel
        channel.start(self.bundle)
        self.addCleanup(channel.close)
        self.assertTrue(board.pcie.remapped)
        self.assertEqual(board.bound, 3)
        for cid in range(1, 258):
            data = bytes([cid & 255])*16
            self.assertEqual(channel.submit(data, cid), cid)
            self.assertEqual(work.pop(), data.ljust(4096, b"\0"))
            self.assertFalse(any(board.vram[0x32000:0x33000]))
            self.assertIsNone(board.live)
        self.assertEqual(board.tail, 2)
        self.assertTrue(channel.close())
        self.assertTrue(board.stopped)
        self.assertFalse(board.pcie.remapped)
        self.assertFalse(any(board.vram))

    def test_model_corrupt_fifo(self):
        class Broken(nv_model.Board):
            def post(self, loan, push, first, entries, tail):
                entries = bytes([entries[0] ^ 1]) + entries[1:]
                super().post(loan, push, first, entries, tail)

        work = []
        board = Broken(5, 9, 18, consume_tile=work.append)
        channel = board.channel
        channel.start(self.bundle)
        with self.assertRaises(OSError):
            channel.submit(bytes(16), 9)
        self.assertFalse(work)
        self.assertTrue(board.stopped)
        self.assertFalse(board.pcie.remapped)
        self.assertIsNone(channel.loan)
        self.assertFalse(channel.online)

    def test_model_compute_fault(self):
        def fail(raw):
            raise OSError("tile failed")
        board = nv_model.Board(6, 7, 9, consume_tile=fail)
        channel = board.channel
        channel.start(self.bundle)
        with self.assertRaisesRegex(OSError, "tile failed"):
            channel.submit(b"T"*4096, 1)
        self.assertTrue(board.stopped)
        self.assertFalse(board.pcie.remapped)
        self.assertFalse(any(board.vram))

    def test_bind(self):
        board, channel = self.open()
        self.assertEqual(board.commands, [rpc(i, kind, request=True) for i, kind in enumerate(CLASSES)])
        plan = board.plan
        self.assertEqual(plan.address, 0x20d000)
        self.assertEqual(unpack_from("<2Q", plan.tables, 8192), (0x200000, 0x201000))
        self.assertEqual(plan.parts[0].pages, b"\t"*4097+bytes(4095))
        with self.assertRaises(ValueError):
            prepare(self.bundle, Window(5, 9, 17, 0x200000, 8*4096))
        with self.assertRaises(ValueError):
            channel.start(self.bundle)

    def test_window(self):
        for tile, frame in ((0x8000, FRAME), (ARENA, 0x201000), (ARENA, 0x80000), (ARENA, 1 << 39)):
            board = Board()
            channel = Channel(board, WINDOW, HANDLES, tile, frame)
            with self.assertRaises(ValueError):
                channel.start(self.bundle)
            self.assertEqual(board.actions, [])
            self.assertEqual(board.pcie.writes, [])

    def test_isolation(self):
        board = Board()
        board.pcie.fault = "remap"
        channel = Channel(board, WINDOW, HANDLES, ARENA, FRAME)
        with self.assertRaises(OSError):
            channel.start(self.bundle)
        self.assertFalse(channel.online)
        self.assertFalse(board.actions)
        self.assertTrue(board.pcie.blocked)
        self.assertFalse(board.pcie.read(4) & 4)
        board, channel = self.open()
        board.pcie.fault = "drain"
        board.fault = "timeout"
        with self.assertRaises(OSError):
            channel.submit(bytes(16), 1)
        self.assertEqual(board.actions, ["start", "post", "reset"])
        self.assertFalse(board.pcie.read(4) & 7)
        self.assertIsNotNone(channel.loan)
        board.pcie.fault = None
        self.assertTrue(channel.recover())
        self.assertEqual(board.actions[-1], "drain")
        self.assertIsNone(channel.loan)

    def test_refused(self):
        for fault in ("wpr", "stale", "timeout", "integer"):
            board = Board()
            board.fault = fault
            channel = Channel(board, WINDOW, HANDLES, ARENA, FRAME)
            with self.assertRaises(OSError):
                channel.start(self.bundle)
            self.assertFalse(channel.online)
            self.assertEqual(board.actions, ["start", "reset", "drain"])
            with self.assertRaises(ValueError):
                channel.submit(bytes(16), 1)

    def test_tiling(self):
        board, channel = self.open()
        for bad in (b"", bytes(4097), bytes(15), bytearray(16)):
            with self.assertRaises(ValueError):
                channel.submit(bad, 1)
        board.fault = "busy"
        with self.assertRaises(ValueError):
            channel.submit(bytes(16), 1)
        board.fault = None
        self.assertEqual(channel.submit(bytes(4096), 1), 1)
        self.assertIsNone(channel.loan)
        self.assertEqual(board.polls, 2)
        self.assertEqual(board.actions, ["start", "post", "drain"])
        self.assertEqual(unpack_from("<4I", board.ring), (0x10002000, 0x4405, 0x10002080, 0x4005))
        self.assertEqual(unpack_from("<17I", board.push), (
            0x20018000, 0xc7b5, 0x20088100, 5, 0x10003000, 5, 0x10004000, 4096, 4096, 4096, 1,
            0x20038090, 5, 0x10006000, 1, 0x200180c0, 0x18e))
        self.assertEqual(unpack_from("<16I", board.push, 128), (
            0x20042004, 5, 0x10006000, 1, 1, 0x20012000, 0xc9c0, 0x200120ad, 0x5100050,
            0x200120b0, 3, 0x20042004, 5, 0x10006004, 1, 0x1000002))
        with self.assertRaises(ValueError):
            channel.submit(bytes(16), 1)
        for i in range(2, 258):
            self.assertEqual(channel.submit(bytes(16), i), i)
        self.assertEqual((channel.stamp, channel.tail, board.last), (257, 2, 0))

    def test_reset(self):
        for fault in ("stale", "timeout", "short", "get", "stamp"):
            board, channel = self.open()
            board.fault = fault
            board.reset_ok = False
            with self.assertRaises(OSError):
                channel.submit(b"T"*16, 44)
            self.assertEqual(board.actions, ["start", "post", "reset"])
            self.assertEqual(channel.loan.data, b"T"*16+bytes(4080))
            self.assertFalse(channel.online)
            board.reset_ok, board.fence_ok = True, False
            self.assertFalse(channel.recover())
            self.assertIsNotNone(channel.loan)
            board.fence_ok = True
            self.assertTrue(channel.recover())
            self.assertIsNone(channel.loan)
            self.assertFalse(channel.recover())
            with self.assertRaises(ValueError):
                channel.submit(bytes(16), 45)

    def test_drain(self):
        board, channel = self.open()
        board.fence_ok = False
        with self.assertRaises(OSError):
            channel.submit(bytes(16), 1)
        self.assertEqual(board.actions, ["start", "post", "drain", "reset", "drain"])
        self.assertIsNotNone(channel.loan)
        board.fence_ok = True
        self.assertTrue(channel.recover())

    def test_missing_ack(self):
        board, channel = self.open()
        board.reset_ok = board.fence_ok = None
        with self.assertRaises(OSError):
            channel.submit(bytes(16), 42)
        self.assertEqual(board.actions, ["start", "post", "drain", "reset"])
        self.assertIsNotNone(channel.loan)
        board.reset_ok = True
        self.assertFalse(channel.close())
        self.assertIsNotNone(channel.loan)
        board.fence_ok = True
        self.assertTrue(channel.close())
        self.assertIsNone(channel.loan)
        self.assertFalse(channel.online)

    def test_close(self):
        board, channel = self.open()
        channel.submit(bytes(16), 1)
        self.assertTrue(channel.close())
        self.assertTrue(channel.close())
        self.assertEqual(board.actions, ["start", "post", "drain", "reset", "drain"])
        with self.assertRaises(ValueError):
            channel.submit(bytes(16), 2)
        with self.assertRaises(ValueError):
            channel.start(self.bundle)


if __name__ == "__main__":
    unittest.main(verbosity=2)
