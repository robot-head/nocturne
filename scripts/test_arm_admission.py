"""Check the final Arm policy at the same ELF boundary used at boot."""
import struct
import unittest

import local_library


def arm_image():
    image = bytearray(12292)
    struct.pack_into("<16sHHIQQQIHHHHHH", image, 0, b"\x7fELF\x02\x01\x01", 2, 183, 1,
                     0x400000, 64, 0, 0, 64, 56, 3, 0, 0, 0)
    for i, (flags, base, count) in enumerate(((5, 0x400000, 12), (4, 0x500000, 4), (6, 0x520000, 4))):
        struct.pack_into("<II6Q", image, 64+56*i, 1, flags, 4096*(1+i), base, 0, count, count, 4096)
    struct.pack_into("<III", image, 4096, 0xd503245f, 0xd503201f, 0xd65f03c0)
    return image


class Overlay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.loader = local_library.load("astral/loader", "check", {"capsule": ("u64", "bytes")},
                                        ("astral", "nucleus"))

    def accepted(self, image):
        return self.loader.call("capsule", 2, bytes(image))

    def test_apple_range(self):
        image = arm_image()
        self.assertEqual(self.accepted(image), 12)
        for word in range(0xd51ef000, 0xd51f0000):
            struct.pack_into("<I", image, 4100, word)
            self.assertEqual(self.accepted(image), 0, hex(word))
        for word in (0xd51eefff, 0xd51f0000, 0xd53ef000, 0xd53effff):
            struct.pack_into("<I", image, 4100, word)
            self.assertEqual(self.accepted(image), 12, hex(word))

    def test_immutable_code_only(self):
        for word in (0xd51ba280, 0xd51b3280, 0xd51b3380, 0xd51ef000):
            image = arm_image()
            for off in (8192, 12288):
                struct.pack_into("<I", image, off, word)
            self.assertEqual(self.accepted(image), 12)
            for at in (4096, 4100, 4104):
                for rt in range(32):
                    changed = image.copy()
                    struct.pack_into("<I", changed, at, word | rt)
                    self.assertEqual(self.accepted(changed), 0, (at, hex(word | rt)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
