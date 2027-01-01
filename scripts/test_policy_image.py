"""Exercise Vesper's verified result protocol on all three Linux ISAs."""
import os
from pathlib import Path
import platform
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest

from blake3 import blake3

from policy_image import START, TARGETS, check_image, seal, text_id, verified_build
from policy_model import PREFERENCE


class PolicyImage(unittest.TestCase):
    def test_native(self):
        for arch, cpu in TARGETS.items():
            for model, mode in PREFERENCE.items():
                with self.subTest(model=model, target=arch), TemporaryDirectory() as tmp:
                    data, identifier = verified_build(model, arch)
                    self.assertEqual(identifier, blake3(data[START:]).digest())
                    check_image(model, arch, data, identifier)
                    # Only run the output of the local trusted build.
                    path = Path(tmp)/"policy"
                    path.write_bytes(data)
                    path.chmod(0o700)
                    command = [] if platform.machine() == cpu else [os.getenv("QEMU_USER_"+cpu.upper(), "qemu-"+cpu)]
                    p = subprocess.run([*command, path], check=True, capture_output=True, timeout=30)
                    self.assertEqual(p.stdout, struct.pack("<Q", mode))
                    for at in (0, 16, 18, 24, 32, 56, 68, 72, 80, 96, 104, 112, 120):
                        other = bytearray(data)
                        other[at] ^= 1
                        with self.assertRaises(ValueError, msg=f"header byte {at}"):
                            text_id(bytes(other), arch)
                    changed = data[:-1]+bytes([data[-1]^1])
                    with self.assertRaises(ValueError):
                        check_image(model, arch, changed, identifier)
                    opposite = next(m for m in PREFERENCE if m != model)
                    with self.assertRaises(ValueError):
                        check_image(opposite, arch, data, identifier)

    def test_frame_bounds(self):
        image, _ = verified_build("policy-ranked-v1", "rv64")
        code = image[START:]
        self.assertGreater(seal().call("frames", code), 0)
        for pattern, replacement in ((0x97, 0x80000097), (0x113423, 0x813423),
                                     (0x813083, 0x13083), (0x8067, 0x18067)):
            original = struct.pack("<I", pattern)
            self.assertIn(original, code)
            bad = code.replace(original, struct.pack("<I", replacement))
            self.assertEqual(seal().call("frames", bad), 0)
        for test in (code[:7], code+b"\0", code+struct.pack("<I", 0x40006f)):
            self.assertEqual(seal().call("frames", test), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
