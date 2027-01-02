"""Synthetic iBoot snapshot, independent wire encoders and scripted ASC."""
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from apple_agx_dcp import Agx, Dcp, Grant, PAGE, engine, words
import agx_model
import dcp_model
import dart
from astral_cli import subdirectory
from astral_firmware import APPLE, Bundle
from astral_store import Store
from rtkit import Kind, Mailbox
from test_identity import invoke
from test_rtkit import Board as Asc, HELLO, AP, ON, DONE, msg

GRANT = Grant(9, 2, 1, 94, 0x400000, tuple(0x100000 + i*PAGE for i in range(10)))


def handshake(companion):
    mask = 1 | (1 << (companion - 32))
    return [(HELLO, 0), (msg(8, 1), 0), (msg(8, DONE | (1 << 32) | mask), 0), (ON, 0), (AP, 0)]


class ComputeBoard(agx_model.Board):
    fault = None
    reset_ok = fence_ok = True

    def __init__(self):
        super().__init__()
        self.sent = []
        self.log = []

    def install(self, grant, owner):
        self.log.append("install")
        ack = super().install(grant, owner)
        return None if self.fault == "install" else ack

    def queues(self):
        raw = bytearray(super().queues())
        if self.fault == "busy":
            raw[96] ^= 1
        return bytes(raw)

    def write(self, work):
        self.log.append("write")
        self.last = work
        super().write(work)

    def send(self, low, high):
        self.sent.append((low, high))
        super().send(low, high)

    def _kick(self):
        self.log.append("kick")
        if self.fault != "timeout":
            super()._kick()

    def _flag(self, stamp):
        if self.fault == "old":
            super()._flag(stamp-256)
        super()._flag(stamp, 0 if self.fault == "notification" else 0x42000000000000)

    def sample(self, slot):
        sample = bytearray(super().sample(slot))
        offsets = {"fault": 0, "bit": 9, "padding": 37, "stamp": 58, "done": 64,
                   "depth": 144, "tx": 160, "rx": 240}
        if self.fault in offsets:
            sample[offsets[self.fault]] ^= 1
        if self.fault == "size":
            return sample[:-1]
        return sample

    def consume(self, head):
        self.log.append("event")
        super().consume(head)

    def reset(self, stream, epoch, base):
        self.log.append("reset")
        return super().reset(stream, epoch, base) if self.reset_ok else None

    def drain(self, key, reset):
        self.log.append("drain" if reset else "unmap")
        if not self.fence_ok:
            return None
        if self.fault == "late":
            return (*key[:-1], key[-1]+256)
        return super().drain(key, reset)


class DisplayBoard(dcp_model.Board):
    fault = None
    reset_ok = True
    late = None

    def sample(self):
        raw = bytearray(super().sample())
        if self.fault == "short":
            return raw[:-1]
        offsets = {"reader": 64, "writer": 320, "magic": 384, "channel": 392,
                   "seq": 401, "status": 440, "rx": 444, "tx": 452,
                   "length": 460, "cmd": 512, "id": 532}
        if self.fault in offsets:
            raw[offsets[self.fault]] ^= 2
        return raw

    def latch(self, key):
        proof = list(super().latch(key))
        if self.fault == "early":
            proof[6] -= 1
        if self.fault == "missing":
            return None
        if self.fault == "other":
            proof[5] += 1
        return tuple(proof)

    def reset(self, *key):
        return super().reset(*key) if self.reset_ok else None

    def drain(self, key, reset):
        if reset and self.late == key[4]:
            return (*key[:3], key[3]-1, *key[4:])
        if not reset and self.fault == "fence":
            return (*key[:3], key[3]+1, *key[4:])
        return super().drain(key, reset)


class SignedBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(cls.enterClassContext(TemporaryDirectory()))
        keys, public, source, store = (base/k for k in ("keys", "public", "source", "store"))
        keys.mkdir(mode=0o700)
        source.mkdir()
        manifest = ["chip = 0x8132"]
        for i, name in enumerate(APPLE):
            manifest.append(f"{name} = {{ stream = {i}, base = {65536*(i+1)} }}")
            (source/(name+".bin")).write_bytes(bytes([9+i])*PAGE)
        (source/"handoff.toml").write_text("\n".join(manifest))
        vault = ("prism", "--vault", keys, "vault", "--key=builder")
        invoke(*vault, "--action=create")
        public.write_bytes(invoke(*vault, "--action=public"))
        invoke("astral", "init", store, "--publisher", public, "--arch", "aarch64")
        package = invoke("astral", "firmware", "--source", source, "--target", "t8132",
                         "--vault", keys, "--key", "builder")
        root = json.loads(invoke("prism", "--store", store, "astral", "import", data=package))["root"]
        cls.source, cls.store, cls.root = source, store, root


class Graphics(SignedBoard):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.bundle = Bundle(cls.enterClassContext(Store(cls.store)), cls.root, "t8132")
        cls.fd = cls.enterClassContext(subdirectory(cls.source))

    def test_panel(self):
        p = dcp_model.panel(121, 37)
        for bad in (replace(p, hz=23), replace(p, hz=121), replace(p, width=0),
                    replace(p, stride=484), replace(p, stride=448), replace(p, stride=16448),
                    replace(p, tx=p.rx), replace(p, responses=p.frames[1]+PAGE),
                    replace(p, commands=p.scratch+0x2fc000), replace(p, channel=8),
                    replace(p, frames=(p.frames[0], p.frames[0]+PAGE, p.frames[2])),
                    replace(p, frames=(p.frames[0], p.frames[1], (1 << 40)-PAGE))):
            state = bytearray(27*8)
            proof = words(0x23200b0c00000001, 1)
            self.assertFalse(engine().call("display", state, bad.encode(2, 1), proof,
                                           dcp_model.Board(p).queues()))
            self.assertEqual(state, bytes(27*8))

    def test_scanout_reap(self):
        p = dcp_model.panel(121, 37)
        for fault in ("reader", "writer", "magic", "short", "channel", "seq", "status",
                      "rx", "tx", "length", "cmd", "id", "early", "other", "missing", "fence"):
            with self.subTest(fault=fault):
                board = DisplayBoard(p)
                queue = Dcp(board, p)
                queue.start(self.bundle, self.fd)
                self.addCleanup(queue.close)
                queue.present(lambda _: None)
                board.fault = fault
                board.reset_ok = False
                with self.assertRaises(OSError):
                    queue.present(lambda _: None)
                self.assertEqual(len(queue.loans), 2)
                self.assertFalse(queue.online)
                board.reset_ok = True
                for i, addr in enumerate((*p.frames, p.tx)):
                    board.late = addr
                    self.assertFalse(queue.close())
                    self.assertEqual(queue.drained, i)
                    self.assertEqual(len(queue.loans), 2)
                board.late = None
                self.assertTrue(queue.close())
                self.assertFalse(queue.loans)
                self.assertFalse(board.slots)

    def test_scanout_stream(self):
        p = dcp_model.panel(128, 64)
        board = DisplayBoard(p)
        queue = Dcp(board, p)
        queue.start(self.bundle, self.fd)
        self.addCleanup(queue.close)
        space = board.space
        self.assertEqual(space.owner, (queue.owner[2], p.epoch, queue.owner[0]))
        self.assertEqual(len(space.leases), 4)
        self.assertEqual(board.pages[p.tx].mode, dart.READ)
        self.assertEqual(board.pages[p.rx].mode, dart.WRITE)
        queue.present(lambda _: None)
        old = board.pages[p.frames[0]]
        self.assertEqual(old.mode, dart.READ)
        self.assertEqual(len(space.leases), 5)
        with self.assertRaises(OSError):
            space.access(old, old.base, 1, dart.WRITE)
        queue.present(lambda _: None)
        with self.assertRaises(OSError):
            space.access(old, old.base, 1, dart.READ)
        self.assertEqual(len(space.leases), 5)
        self.assertTrue(queue.close())
        self.assertFalse(space.leases)
        self.assertEqual(space.phase, dart.RETIRED)

    def test_scanout_table(self):
        p = dcp_model.panel(128, 64)
        board = DisplayBoard(p)
        queue = Dcp(board, p)
        queue.start(self.bundle, self.fd)
        self.addCleanup(queue.close)
        queue.present(lambda _: None)
        # Unmap only the last page of the latched two-page scanout.
        pos = PAGE+8*((p.frames[0]//PAGE)+1)
        board.space.ram[pos] ^= 1
        try:
            with self.assertRaises(OSError):
                board.image()
        finally:
            board.space.ram[pos] ^= 1
        self.assertEqual(len(board.image()), 32768)

    def test_display(self):
        for hz in (24, 120):
            p = dcp_model.panel(121, 37, hz=hz)
            board = dcp_model.Board(p)
            queue = Dcp(board, p)
            queue.start(self.bundle, self.fd)
            self.addCleanup(queue.close)
            with self.assertRaises(ValueError):
                queue.present(None, due=1_000_000_000//hz-1)
            for i in range(1, 38):
                rgba = bytes([i, 10, 150, 255])*(121*37)
                latch = queue.present(lambda buf: buf.__setitem__(slice(None), rgba))
                self.assertEqual(latch.swap, i)
                self.assertEqual(latch.tick, i*(1_000_000_000//hz))
                self.assertEqual(latch.ticket.serial, i)
                self.assertEqual(latch.ticket.active, (i-1)%3+1)
                self.assertEqual(latch.ticket.recycled, (i-2)%3+1 if i > 1 else 0)
                self.assertEqual(tuple(queue.loans), (p.frames[(i-1)%3],))
                self.assertEqual(board.image(), rgba)
                raw = queue.loans[queue.front].pixels
                row = bytes([150, 10, i, 255])*121+bytes(28)
                self.assertEqual(raw, row*37+bytes(2*PAGE-37*512))
            self.assertEqual(board.rx, (37*384)%4096)
            self.assertTrue(queue.close())
            self.assertTrue(queue.close())
            self.assertFalse(queue.loans)
            self.assertFalse(board.slots)
            self.assertFalse(queue.online)

    def open(self, grant=GRANT):
        board = ComputeBoard()
        queue = Agx(board, grant)
        queue.start(self.bundle, self.fd)
        self.assertEqual(queue.mailbox.stream, 1)
        return board, queue

    def test_measurements(self):
        raw = self.source/"agx.bin"
        old = raw.read_bytes()
        raw.write_bytes(bytes(PAGE))
        board = ComputeBoard()
        try:
            with self.assertRaises(ValueError):
                Agx(board, GRANT).start(self.bundle, self.fd)
            self.assertEqual(board.sent, [])
        finally:
            raw.write_bytes(old)
        for fb, ep in ((False, 35), (True, 55)):
            board, box = Asc(handshake(ep)), Mailbox()
            self.assertEqual(box.start_graphics(self.bundle, self.fd, "dcp", 1, 0x800000,
                                                framebuffer=fb).kind, Kind.SEND)
            self.assertEqual(box.pump(board).kind, Kind.READY)
            self.assertEqual((box.stream, box.ready >> 48), (2, 32+256*ep))

    def test_grant(self):
        ready = words(0x21200b0c00000001, 9)
        for g in (replace(GRANT, lane=4), replace(GRANT, context=0), replace(GRANT, event=128),
                  replace(GRANT, epoch=10), replace(GRANT, scratch=GRANT.pages[0]),
                  *(replace(GRANT, pages=(*GRANT.pages[:-1], v))
                    for v in (0, 0x21000, GRANT.pages[1], 1 << 40))):
            state = bytearray(176)
            self.assertFalse(engine().call("compute", state, g.encode(1), ready))
            self.assertEqual(state, bytes(176))

    def test_install(self):
        board = ComputeBoard()
        queue = Agx(board, replace(GRANT, event=128))
        with self.assertRaises(ValueError):
            queue.start(self.bundle, self.fd)
        self.assertEqual(board.log, ["reset"])
        board = ComputeBoard()
        board.fault = "install"
        queue = Agx(board, GRANT)
        with self.assertRaises(OSError):
            queue.start(self.bundle, self.fd)
        self.assertEqual(board.log, ["install", "reset", "drain"])
        self.assertTrue(queue.close())

    def test_ring(self):
        board, queue = self.open()
        for invalid in (b"", bytes(15), bytes(PAGE+16), bytearray(16)):
            with self.assertRaises(ValueError):
                queue.submit(invalid, 1)
        board.fault = "busy"
        with self.assertRaises(ValueError):
            queue.submit(bytes(16), 1)
        self.assertEqual(board.log, ["install"])
        board.fault = "old"
        self.assertEqual(queue.submit(b"k"*32, 1), 256)
        self.assertEqual(board.last.data, b"k"*32+bytes(PAGE-32))
        self.assertEqual(board.log, ["install", "write", "kick", "event", "event", "unmap"])
        with self.assertRaises(ValueError):
            queue.submit(bytes(32), 1)
        board.fault = None
        for i in range(2, 1282):
            self.assertEqual(queue.submit(bytes(32), i), i*256)
        self.assertEqual((board.head, board.tail, board.read), (1, 1, 2))
        self.assertTrue(queue.close())
        self.assertTrue(queue.close())
        self.assertEqual(board.log[-2:], ["reset", "drain"])
        self.assertIsNone(queue.loan)
        with self.assertRaises(ValueError):
            queue.submit(bytes(16), 1282)

    def test_events(self):
        for fault in ("timeout", "notification", "fault", "bit", "size", "padding", "done",
                      "depth", "stamp", "tx", "rx", "late"):
            with self.subTest(fault=fault):
                board, queue = self.open()
                board.fault, board.reset_ok = fault, False
                with self.assertRaises(OSError):
                    queue.submit(bytes(PAGE), 15)
                self.assertIsNotNone(queue.loan)
                self.assertFalse(queue.online)
                self.assertEqual(board.log[-1], "reset")
                board.reset_ok, board.fence_ok = True, False
                self.assertFalse(queue.close())
                self.assertIsNotNone(queue.loan)
                board.fence_ok = True
                if fault == "late":
                    self.assertFalse(queue.close())
                    self.assertIsNotNone(queue.loan)
                board.fault = None
                self.assertTrue(queue.close())
                self.assertIsNone(queue.loan)
                self.assertFalse(queue.online)

    def test_mapped_work(self):
        seen = []

        def consume(data):
            seen.append(data)
            ctx = board.context
            self.assertEqual(len(ctx.leases), 10)
            self.assertTrue(ctx.resolve(9, 0, PAGE))
            with self.assertRaises(OSError):
                ctx.resolve(9, 0, 1, True)

        board = agx_model.Board(consume_tile=consume)
        queue = Agx(board, GRANT)
        queue.start(self.bundle, self.fd)
        self.addCleanup(queue.close)
        self.assertEqual(len(board.context.leases), 9)
        for cid in (1, 2):
            tile = bytes([cid])*64
            self.assertEqual(queue.submit(tile, cid), cid*256)
            self.assertEqual(seen[-1], tile.ljust(PAGE, b"\0"))
            self.assertEqual(len(board.context.leases), 9)
            with self.assertRaises(OSError):
                board.context.resolve(9, 0, 1)
        self.assertTrue(queue.close())
        self.assertFalse(board.region.active)
        self.assertFalse(board.region.bank.enabled)
        self.assertEqual(board.region.read(GRANT.context), 0)

    def test_mapped_fault(self):
        seen = []
        board = agx_model.Board(consume_tile=seen.append)
        queue = Agx(board, GRANT)
        queue.start(self.bundle, self.fd)
        # A stale work command pointer must stop the dispatch before the
        # board can read even the first tile byte.
        board.context.ram[2*PAGE + 8*(GRANT.pages[3] >> 14)] ^= 1
        with self.assertRaises(OSError):
            queue.submit(bytes(16), 1)
        self.assertFalse(seen)
        self.assertTrue(board.stopped)
        self.assertFalse(board.region.active)
        self.assertIsNone(queue.loan)
        self.assertFalse(queue.online)


if __name__ == "__main__":
    unittest.main(verbosity=2)
