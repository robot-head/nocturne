from struct import pack
import subprocess
import unittest

from glass_layout import Layer, compose
from glass_planes import Picker, worker


class Overlays(unittest.TestCase):
    def test_eligibility(self):
        layout = compose(512, 256, (
            Layer(2, 2, 16, 16, 64, 64), Layer(3, 1, 0, 0, 48, 48),
            Layer(4, 3, 81, 16, 64, 64), Layer(5, 4, 176, 16, 96, 96)))
        with Picker() as picker:
            self.assertEqual(picker.plan(layout).primary, layout.paint)
            for i in range(12):
                result = picker.plan(layout, available=range(4), opaque=(0, 1, 2))
                self.assertEqual(tuple(p.index for p in result.overlays), (0,))
                self.assertEqual(tuple(p.index for p in result.primary), (1, 2, 3))
                result = picker.plan(layout, available=range(4), opaque=range(4), xray=True)
                self.assertEqual(result.primary, layout.paint)
                self.assertFalse(result.overlays)
            result = picker.plan(layout, available=(0, 2, 3), opaque=(0, 2, 3), align=1)
            self.assertEqual(tuple(p.index for p in result.overlays), (0, 2, 3))
            with self.assertRaises(ValueError):
                picker.plan(layout, available=(5,))
            with self.assertRaises(ValueError):
                picker.plan(layout, align=0)

    def test_wire(self):
        for packet, status in (((), 0), ((3,), 1), ((1, 1, 1, 1), 2),
                               ((1, 0, 0, 0, 0, 0), 2)):
            result = subprocess.run([worker()], input=pack(f"<{len(packet)}Q", *packet),
                                    capture_output=True, timeout=15)
            self.assertEqual((result.stdout, result.returncode), (b"", status))


if __name__ == "__main__":
    unittest.main(verbosity=2)
