from struct import pack
import subprocess
import unittest

from display_pipe import broker, read, FRAME, DISPLAY, DELIVERY
from glass_render import HEADER, COMMAND


class Gate(unittest.TestCase):
    def setUp(self):
        self.image = pack("<4sIIHH", b"NDF1", 10, 3, 1, 0)+bytes(120)
        self.rect = COMMAND.pack(1, 0x00ffffff, 0, 0, 160*256, 30*256, 0, 0, 0, 0)
        self.label = COMMAND.pack(11, 0xff, 10*256, 20*256, 14*256, 0, 5, 0, 0, 0)
        self.scene = HEADER.pack(b"NVG1", 160, 30, 2, 5, 0xffffffff)+self.rect+self.label+b"Hello"

    def test_lanes(self):
        self.assertEqual(read(FRAME, self.image), (10, 3))
        self.assertEqual(read(DISPLAY, self.scene), (160, 30))
        for lane, value in ((FRAME, self.scene), (DISPLAY, self.image), (FRAME, self.image[:-1]),
                            (DISPLAY, self.scene+b"!"), (DISPLAY, self.scene[:64]),
                            (FRAME, b""), (DISPLAY, bytearray(self.scene)), (True, self.image)):
            with self.assertRaises(ValueError):
                read(lane, value)

    def test_full(self):
        packet = pack("<4sIIHH", b"NDF1", 2048, 512, 1, 0)+bytes(4194304)
        self.assertEqual(read(FRAME, packet), (2048, 512))
        with self.assertRaises(ValueError):
            read(FRAME, packet+b"x")

    def test_crossing(self):
        for lane in (0, 1, 2, 3):
            for size in (0, 19, len(self.scene)-1, len(self.scene)+1, (1 << 64)-1):
                wire = DELIVERY.pack(b"NDP1", lane, size)+self.scene
                p = subprocess.run([broker()], input=wire, capture_output=True, timeout=10)
                self.assertNotEqual(p.returncode, 0)
                self.assertEqual(p.stdout, b"")

    def test_records(self):
        for offset in (0, 4, 12, 16, 20, 24, 28, 36, 40, 48, 52, 60, 68, 80, 84, 88, 92, 100):
            packet = bytearray(self.scene)
            packet[offset:offset+4] = b"\xff\xff\xff\xff" if offset not in (20, 28, 68) else bytes(4)
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                read(DISPLAY, bytes(packet))


if __name__ == "__main__":
    unittest.main(verbosity=2)
