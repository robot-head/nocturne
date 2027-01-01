from struct import pack, iter_unpack
import subprocess
import unittest

from display import Plane, worker
from rendezvous import Protocol, complete


class Display(unittest.TestCase):
    def test_protocol(self):
        for profile in Protocol:
            self.assertEqual(complete(profile, 2, 3, 3, 4), 4)
            with self.assertRaises(ValueError):
                complete(profile, 2, 3, 5, 4)

    def test_rotation(self):
        with Plane(32, 40) as plane:
            for i in range(12):
                def draw(view):
                    self.assertEqual(len(view), 32*40*4)
                    view[:] = bytes([i])*len(view)

                def latch(view):
                    self.assertTrue(view.readonly)
                    self.assertEqual(view[-1], i)
                    with self.assertRaises(RuntimeError):
                        plane.present(draw, latch)

                result = plane.present(draw, latch)
                self.assertEqual(result.serial, i+1)
                self.assertEqual(result.active, i % 3+1)
                self.assertEqual(result.recycled, ((i-1) % 3+1) if i else 0)
                with self.assertRaises(ValueError):
                    plane.present(draw, latch, tick=result.tick)

    def test_interrupt(self):
        def failed(_):
            raise InterruptedError()

        for index in range(2):
            with Plane(4, 4) as plane:
                process = plane._queue
                steps = [lambda _: None]*2
                steps[index] = failed
                with self.assertRaises(InterruptedError):
                    plane.present(*steps)
                self.assertEqual(process.returncode, 2)
                self.assertFalse(plane._buffers)

    def test_queue(self):
        for words, status, expected in (
                ((0, 7), 1, ()), ((2, 7, 4), 2, ()), ((2, 7, 1), 2, (1,)),
                ((2, 7, 1, 3), 2, (1,)), ((2, 7, 1, 1), 2, (1, 1)),
                ((2, 7, 1, 1, 12, 1), 2, (1, 1, 0)),
                ((2, 7, 1, 1, 12, 2, 2, 11), 2, (1, 1, 0, 2, 2)),
                ((2, 7, 1, 1, 12, 2, 2, 13), 0, (1, 1, 0, 2, 2, 1))):
            p = subprocess.run([worker()], input=pack(f"<{len(words)}Q", *words),
                               capture_output=True, timeout=15)
            self.assertEqual(p.returncode, status)
            self.assertEqual(tuple(n for n, in iter_unpack("<Q", p.stdout)), expected)


if __name__ == "__main__":
    unittest.main(verbosity=2)
