"""Bounded Wayland request processing and compositor-owned chrome."""
from array import array
import os
from pathlib import Path
import platform
import select
import socket
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
import unittest

from aegis_vm import END, PROJECT, START, WAYLAND, capture, parse
from capsule import TARGETS
from native import compile_object
from rv64 import ROOT, zig
from wayland_bridge import ARGB, EXPORTS, HEADER, XRGB, Stream, engine, frame_limit, import_frame


OFFER = 0xff000000
MIME = b"text/plain;charset=utf-8"


def u32(*values):
    return struct.pack("<"+"I"*len(values), *values)


def string(raw):
    return u32(len(raw)+1)+raw+bytes(4-len(raw)%4)


def request(target, opcode, payload=b""):
    return u32(target, (len(payload)+8) << 16 | opcode)+payload


class Wire(unittest.TestCase):
    def setUp(self):
        self.words = bytearray(8192)
        self.reply = bytearray(72)

    def call(self, target, opcode, payload=b"", expect=1):
        data = request(target, opcode, payload)
        self.assertEqual(engine().call("step", self.words, data, self.reply), expect,
                         (target, opcode, payload))
        return struct.unpack("<9Q", self.reply)

    def init(self):
        self.call(1, 1, u32(2), 3)
        self.call(1, 0, u32(3), 2)
        self.call(2, 0, u32(1)+string(b"wl_compositor")+u32(4, 3))
        self.call(2, 0, u32(2)+string(b"wl_shm")+u32(1, 4), 4)
        self.call(2, 0, u32(3)+string(b"xdg_wm_base")+u32(1, 5))
        self.call(3, 0, u32(6))
        self.call(5, 2, u32(7, 6))
        self.call(7, 1, u32(8))
        self.call(8, 2, string(b"client"))
        self.assertEqual(self.call(6, 6, expect=8)[:3], (6, 7, 8))
        self.call(7, 4, u32(1))
        self.call(4, 0, u32(9, 4096), 5)

    def test_commit(self):
        self.init()
        self.call(9, 0, u32(10, 8, 8, 4, 48, 1), 6)
        self.call(9, 1, expect=7)
        self.call(6, 1, u32(10, 0, 0))
        self.call(6, 2, u32(0, 0, 8, 4))
        self.call(6, 3, u32(9))
        self.assertEqual(self.call(6, 6, expect=9), (6, 10, 8, 8, 4, 48, 1, 8, 9))
        self.call(10, 0, expect=7)

    def test_reject(self):
        for req in (b"", u32(1, 8<<16), u32(0, 12<<16, 2), u32(1, 8<<16, 2),
                    u32(1, 12<<16, 0), u32(1, 12<<16, 1), u32(1, 12<<16, 128)):
            self.assertEqual(engine().call("step", self.words, req, self.reply), 0)
        self.call(1, 1, u32(2), 3)
        for name, n, version, obj in ((b"wl_shm", 1, 1, 3), (b"wl_shm", 2, 2, 3),
                                     (b"wl_shm", 2, 1, 2), (b"wl_shm", 2, 1, 4096),
                                     (b"wl_shm\0", 2, 1, 3), (b"wl_data_device_manager", 4, 1, 3)):
            self.call(2, 0, u32(n)+string(name)+u32(version, obj), 0)

    def test_shape(self):
        self.init()
        self.call(7, 4, u32(1), 0)
        self.call(6, 1, u32(9, 0, 0), 0)
        self.call(4, 0, u32(9, 1024), 0)
        self.call(4, 0, u32(11, 1<<25), 0)
        for args in ((10, 0, 1, 0, 4, 0), (10, 0, 0xffffffff, 1, 4, 0),
                     (10, 0, 4, 4, 12, 0), (10, 1, 32, 32, 128, 1),
                     (10, 0, 4, 4, 16, 2), (10, 0, 4, 4, 17, 1)):
            self.call(9, 0, u32(*args), 0)
        self.call(9, 0, u32(10, 0, 32, 32, 128, 1), 6)
        self.call(6, 1, u32(10, 0, 0))
        self.call(10, 0, expect=0)
        self.call(6, 3, u32(11))
        self.call(6, 3, u32(12), 0)

    def test_seat(self):
        def input_event(tag, a, b, expected):
            packet = u32(tag, 333, a, b)
            self.assertEqual(engine().call("input", self.words, packet, self.reply), expected)
            return struct.unpack("<9Q", self.reply)

        self.init()
        bind = u32(4)+string(b"wl_seat")+u32(6, 11)
        self.call(2, 0, bind, 0)
        input_event(2, 1, 0, 0)
        struct.pack_into("<Q", self.words, 8*8, 1)
        self.call(2, 0, u32(4)+string(b"wl_seat")+u32(7, 11), 0)
        self.assertEqual(self.call(2, 0, bind, 10)[:3], (2, 11, 6))
        self.call(11, 0, u32(12))
        self.call(11, 1, u32(13), 11)
        self.call(11, 1, u32(14), 0)
        self.call(11, 2, u32(14), 0)
        self.call(12, 0, u32(3, 6, 0, 0), 0)
        self.call(2, 0, u32(5)+string(b"wl_data_device_manager")+u32(3, 14))
        self.call(14, 1, u32(15, 13), 0)
        self.call(14, 1, u32(15, 11))
        self.call(15, 1, u32(0, 1), 0)
        input_event(2, 1, 0, 0)
        self.call(9, 0, u32(10, 0, 16, 32, 64, 1), 6)
        self.call(6, 1, u32(10, 0, 0))
        self.call(6, 6, expect=9)
        input_event(6, 30, 0, 1)
        self.assertEqual(input_event(2, 1, 0, 2)[:3], (6, 13, 12))
        for tag, x, y in ((2, 2, 0), (6, 0, 0), (6, 30, 2), (5, 0, 101), (4, 12, 1)):
            input_event(tag, x, y, 0)
        input_event(6, 30, 5, 6)
        input_event(4, 272, 1, 1)
        input_event(3, 16, 0, 1)
        input_event(3, 15, 32, 1)
        self.assertEqual(input_event(3, 15, 31, 3)[4:8], (333, 15, 31, 6))
        input_event(4, 272, 1, 4)
        input_event(4, 272, 1, 1)
        input_event(5, 0, 0xffffffff, 5)
        self.assertEqual(input_event(7, 0, 0, 7)[8], 15)
        input_event(2, 0, 0, 2)
        input_event(6, 30, 0, 1)
        for obj, opcode in ((12, 1), (13, 0), (15, 2), (11, 3)):
            self.call(obj, opcode, expect=7)
        self.assertEqual(input_event(2, 1, 0, 2)[1:3], (0, 0))

    def test_frame(self):
        def frame(pixel, fmt=ARGB, **kw):
            fields = dict(obj=3, w=1, h=1, fmt=fmt, iova=0, tint=0, pad=0)
            fields.update(kw)
            return import_frame(HEADER.pack(*fields.values())+pixel, 5)
        pixel = bytes([0, 64, 128, 128])
        self.assertEqual(frame(pixel).rgba, bytes([255, 128, 0, 128]))
        self.assertEqual(frame(pixel, XRGB).rgba, bytes([128, 64, 0, 255]))
        self.assertEqual(frame(pixel).tint, 0xf4ac51)
        for overrides in (dict(fmt=0), dict(obj=1), dict(w=2), dict(iova=4096),
                          dict(tint=0x123456), dict(pad=1)):
            with self.assertRaises(ValueError):
                frame(pixel, **overrides)

    def test_selection(self):
        def send(cmd, size, expect):
            self.assertEqual(engine().call("input", self.words, u32(cmd, 0, size, 0), self.reply),
                             expect)
            return struct.unpack("<9Q", self.reply)[:2]

        struct.pack_into("<Q", self.words, 8*8, 1)
        self.init()
        self.call(9, 0, u32(10, 0, 2, 2, 8, 1), 6)
        self.call(6, 1, u32(10, 0, 0))
        self.call(6, 6, expect=9)
        self.call(2, 0, u32(4)+string(b"wl_seat")+u32(6, 11), 10)
        self.call(2, 0, u32(5)+string(b"wl_data_device_manager")+u32(3, 12))
        send(2, 1, 2)
        send(8, 1, 1)
        self.call(12, 1, u32(13, 11))
        self.call(12, 1, u32(14, 11), 0)
        self.call(OFFER, 1, string(MIME), 0)
        send(8, 0, 0)
        send(8, 4097, 0)
        self.assertEqual(send(8, 3, 8), (13, OFFER))
        self.assertEqual(send(8, 7, 8), (13, OFFER+1))
        self.call(OFFER, 1, string(MIME), 13)
        self.call(OFFER, 2)
        self.call(OFFER, 2, expect=0)
        self.call(OFFER+1, 1, string(b"application/octet-stream"), 0)
        self.assertEqual(self.call(OFFER+1, 1, string(MIME), 12)[1], 7)
        self.call(OFFER+1, 1, string(MIME), 13)
        self.call(OFFER+1, 2)
        send(8, 20, 8)
        send(2, 0, 2)
        send(8, 100, 1)
        send(2, 1, 2)
        self.call(OFFER+2, 1, string(MIME), 13)
        send(8, 4, 8)
        self.call(13, 2, expect=7)
        self.call(12, 1, u32(13, 11))
        self.call(OFFER+3, 1, string(MIME), 13)
        for i in range(4, 64):
            self.assertEqual(send(8, 4096, 8), (13, OFFER+i))
            self.call(OFFER+i, 2, expect=14)
        send(8, 1, 0)
        self.call(OFFER+64, 2, expect=0)

    def test_framing(self):
        payload = HEADER.pack(2, 1, 1, XRGB, 0, 0, 0) + b"\x54\x32\x10\x00"
        frame = WAYLAND+u32(len(payload))+payload
        start = START+u32(0, len(frame), 0)+frame
        self.assertEqual(parse(start+END).stdout, frame)
        result = parse(start+PROJECT+u32(2)+b"ok"+frame+END, wayland=True)
        self.assertEqual(result.project, b"ok")
        self.assertEqual(result.surface.rgba, b"\x10\x32\x54\xff")
        with self.assertRaises(ValueError):
            parse(start+frame+END)
        for bad in (start, start+WAYLAND, start+frame[:-1], start+frame*2,
                    start+WAYLAND+u32(5 << 20), START+u32(1<<8, 0, 0)+frame):
            with self.assertRaises(ValueError):
                parse(bad+END, wayland=True)
        self.assertIsNone(parse(START+u32(2<<8, 0, 0)+END, wayland=True).surface)

    def test_private_output(self):
        from aegis_output import save
        with TemporaryDirectory() as work:
            output = Path(work)/"frame.png"
            link = Path(work)/"other"
            save(output, b"one")
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            link.symlink_to(output)
            for name in (output, link):
                with self.assertRaises(FileExistsError):
                    save(name, b"two")
            self.assertEqual(link.read_bytes(), b"one")


class Flow(unittest.TestCase):
    @staticmethod
    def message(serial=8):
        return u32(36)+HEADER.pack(serial, 1, 1, XRGB, 0, 0, 0)+b"abcd"

    def test_credit(self):
        stream = Stream(frame_limit(2, wayland=True, stage2=False))
        frame = self.message()
        for byte in frame[:-1]:
            self.assertIsNone(stream.feed(bytes([byte])))
        self.assertEqual(stream.feed(frame[-1:])[:4], u32(1))
        self.assertEqual(stream.feed(frame)[:4], u32(0))
        self.assertEqual(stream.finish(0).rgba, b"cba\xff")
        self.assertEqual(stream.count, 2)
        with self.assertRaises(ValueError):
            stream.feed(frame)
        self.assertIsNone(stream.finish(1))

    def test_bad_credit(self):
        for n, gui, monitor in ((0, True, False), (241, True, False), (1, True, True),
                                (1, False, False)):
            with self.assertRaises(ValueError):
                frame_limit(n, wayland=gui, stage2=monitor)
        self.assertIsNone(frame_limit(None, wayland=True, stage2=True))
        for data in (u32(32), u32((4 << 20)+33), self.message()*2, self.message(9)):
            stream = Stream(lambda _: True)
            stream.feed(self.message())
            with self.assertRaises(ValueError):
                stream.feed(data)
        stream = Stream(lambda _: True)
        stream.feed(self.message()[:-1])
        with self.assertRaises(ValueError):
            stream.finish(0)
        with self.assertRaises(ValueError):
            Stream(lambda _: None).feed(self.message())

    def test_separate_streams(self):
        # Interleave a display transfer with a binary console message.
        host, peer = socket.socketpair()
        frame = self.message()
        serial = START+u32(0, len(frame), 0)+frame+END
        with host, peer:
            code = f"""import os
os.write(1, {serial[:10]!r})
os.write({peer.fileno()}, {frame!r})
assert os.read({peer.fileno()}, 8)[:4] == bytes(4)
os.write(1, {serial[10:]!r})"""
            result = capture([sys.executable, "-c", code], 20,
                             display=(host, peer, Stream(lambda _: False)))
        self.assertEqual(result.stdout, frame)
        self.assertEqual(result.surface.serial, 8)

    def test_compute_and_display(self):
        # The two ports share a VirtIO bus but cannot exchange credits
        # or inject bytes into the process result.
        class Tile:
            finished = False

            def feed(self, data):
                if data != b"request":
                    raise ValueError("wrong compute port")
                return b"reply"

            def finish(self, status):
                self.finished = status == 0

        gpu = Tile()
        a, b = socket.socketpair()
        c, d = socket.socketpair()
        frame = self.message()
        serial = START+u32(0, 5, 0)+b"guest"+END
        with a, b, c, d:
            code = f"""import os
os.write({d.fileno()}, b"request")
os.write({b.fileno()}, {frame!r})
assert os.read({b.fileno()}, 8)[:4] == bytes(4)
assert os.read({d.fileno()}, 5) == b"reply"
os.write(1, {serial!r})"""
            result = capture([sys.executable, "-c", code], 20, gpu=(c, d, gpu),
                             display=(a, b, Stream(lambda _: False)))
        self.assertEqual(result.stdout, b"guest")
        self.assertEqual(result.surface.serial, 8)
        self.assertTrue(gpu.finished)


@unittest.skipUnless(platform.system() == "Linux" and platform.machine() in TARGETS,
                     "Linux SCM_RIGHTS transport")
class Transfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = Path(cls.enterClassContext(TemporaryDirectory()))
        cls.server = work/"server"
        cls.interactive = work/"interactive"
        (work/"wayland.zig").write_bytes((ROOT/"aegis/data/wayland.zig").read_bytes())
        obj = compile_object(ROOT/"aegis/wayland", work, "wayland", EXPORTS, quiet=True)
        for path, prefix, live in ((cls.server, "", "false"),
                                   (cls.interactive, "pub const wayland_seat = true;\n", "true")):
            source = path.with_suffix(".zig")
            source.write_text(prefix+'pub fn main() !void { try @import("wayland.zig").serve(0, 1, '
                              +live+'); }\n')
            subprocess.run([*zig(), "build-exe", "-O", "ReleaseSmall", "-target",
                            platform.machine()+"-linux-musl", source, obj,
                            "-femit-bin="+str(path)], check=True)

    @staticmethod
    def setup_packet(extra=b""):
        return b"".join((
            request(1, 1, u32(2)),
            request(2, 0, u32(1)+string(b"wl_compositor")+u32(4, 3)),
            request(2, 0, u32(2)+string(b"wl_shm")+u32(1, 4)),
            request(2, 0, u32(3)+string(b"xdg_wm_base")+u32(1, 5)),
            request(3, 0, u32(6)), request(5, 2, u32(7, 6)), request(7, 1, u32(8)),
            request(6, 6), request(7, 4, u32(1)),
            extra,
            request(4, 0, u32(9, 28)), request(9, 0, u32(10, 4, 2, 2, 12, 1)),
            request(9, 1), request(6, 1, u32(10, 0, 0)), request(6, 6)))

    def commit(self, fds, *, accept=False):
        packet = self.setup_packet()
        rights = [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array("i", fds))] if fds else []
        client, peer = socket.socketpair()
        with client, peer:
            # Rights arrive in the middle of the first header. They must
            # remain available until create_pool, even across other events.
            client.sendall(packet[:2])
            self.assertEqual(client.sendmsg([packet[2:5]], rights), 3)
            client.sendall(packet[5:])
            client.shutdown(socket.SHUT_WR)
            proc = subprocess.run([self.server], stdin=peer, capture_output=True, timeout=10)
            if not accept:
                self.assertNotEqual(proc.returncode, 0)
                self.assertEqual(proc.stdout, b"")
                return
            self.assertEqual(proc.returncode, 0, proc.stderr)
            peer.close()
            with client.makefile("rb") as events:
                self.assertTrue(events.read().endswith(request(10, 0)+request(8, 1)))
            return proc.stdout

    def connect(self):
        client, peer = socket.socketpair()
        port, output = socket.socketpair()
        self.enterContext(client)
        self.enterContext(port)
        client.settimeout(5)
        port.settimeout(5)
        with peer, output, TemporaryFile() as pool:
            proc = self.enterContext(subprocess.Popen([self.interactive], stdin=peer,
                                                       stdout=output, stderr=subprocess.PIPE))
            self.addCleanup(lambda: proc.kill() if proc.poll() is None else None)
            pool.truncate(28)
            extra = (request(2, 0, u32(4)+string(b"wl_seat")+u32(6, 11))
                     + request(2, 0, u32(5)+string(b"wl_data_device_manager")+u32(3, 12))
                     + request(12, 1, u32(13, 11)))
            socket.send_fds(client, [self.setup_packet(extra)], [pool.fileno()])
            # A timeout puts the underlying socket into nonblocking mode.
            # The length and frame payload can arrive in different reads.
            with port.makefile("rb") as wire:
                self.assertEqual(wire.read(4), u32(48))
                self.assertEqual(len(wire.read(48)), 48)
        port.sendall(u32(1, 30, 2, 31, 1, 0))
        self.events = self.enterContext(client.makefile("rb"))
        return proc, port, client

    def expect(self, packet):
        while True:
            head = self.events.read(8)
            self.assertEqual(len(head), 8)
            size = struct.unpack_from("<H", head, 6)[0]
            if head+self.events.read(size-8) == packet:
                return

    def test_pipe(self):
        proc, port, client = self.connect()

        def receive(offer, expected):
            r, w = os.pipe()
            with open(r, "rb") as reader:
                with open(w, "wb"):
                    socket.send_fds(client, [request(offer, 1, string(MIME))], [w])
                self.assertTrue(select.select([reader], [], [], 5)[0])
                self.assertEqual(reader.read(), expected)

        data = "𐍈".encode()*1024
        port.sendall(u32(8, 32, len(data), 0)+data)
        self.expect(request(13, 0, u32(OFFER)))
        self.expect(request(OFFER, 0, string(MIME)))
        self.expect(request(13, 5, u32(OFFER)))
        receive(OFFER, data)
        receive(OFFER, b"")
        port.sendall(u32(8, 33, 4, 0)+b"next")
        self.expect(request(13, 5, u32(OFFER+1)))
        port.sendall(u32(2, 34, 0, 0))
        self.expect(request(13, 5, u32(0)))
        receive(OFFER+1, b"")
        port.sendall(bytes(8))
        self.expect(request(8, 1))
        client.shutdown(socket.SHUT_WR)
        self.assertEqual(proc.wait(timeout=5), 0)

    def test_requires_pipe(self):
        proc, port, client = self.connect()
        port.sendall(u32(8, 32, 4, 0)+b"test")
        self.expect(request(13, 5, u32(OFFER)))
        with TemporaryFile() as file:
            socket.send_fds(client, [request(OFFER, 1, string(MIME))], [file.fileno()])
            self.assertNotEqual(proc.wait(timeout=5), 0)
            self.assertEqual(file.tell(), 0)

    def test_descriptors(self):
        with TemporaryFile() as pool:
            fd = pool.fileno()
            self.commit([])
            self.commit([fd])
            pool.write(b"skipabcdefghskipijklmnopskip")
            pool.flush()
            self.assertEqual(self.commit([fd], accept=True),
                             HEADER.pack(6, 2, 2, XRGB, 0, 0, 0)+b"abcdefghijklmnop")
            for count in (2, 16, 17):
                self.commit([fd]*count)
        with open(os.devnull, "rb") as stream:
            self.commit([stream.fileno()])


if __name__ == "__main__":
    unittest.main()
