"""Bounded Wayland request processing and compositor-owned chrome."""
import struct
import unittest

from wayland_bridge import ARGB, HEADER, XRGB, engine, import_frame


def u32(*values):
    return struct.pack("<"+"I"*len(values), *values)


def string(raw):
    return u32(len(raw)+1)+raw+bytes(4-len(raw)%4)


class Wire(unittest.TestCase):
    def setUp(self):
        self.words = bytearray(8192)
        self.reply = bytearray(72)

    def call(self, target, opcode, payload=b"", expect=1):
        data = u32(target, (len(payload)+8) << 16 | opcode)+payload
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


if __name__ == "__main__":
    unittest.main()
