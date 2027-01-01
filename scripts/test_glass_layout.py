import random
import unittest

from glass_layout import Layer, compose


class Layout(unittest.TestCase):
    def test_transactions(self):
        layers = (Layer(2, 1, 4, 8, 64, 32),
                  Layer(3, 255, 10, 5, 50, 26, 2, 0),
                  Layer(4, 5, 6, 5, 10, 20, 3, 1),
                  Layer(7, 2, 18, 36, 55, 4))
        for x, y, owner in ((19, 4, None), (19, 10, 2), (19, 18, 3), (20, 18, 4), (20, 36, 7)):
            tx = compose(128, 64, layers, pointer=(x, y))
            self.assertEqual(tx.hit and tx.hit.owner, owner)
            self.assertEqual([r.depth for r in tx.paint], [1, 2, 3, 1])
            self.assertEqual([r.order >> 40 for r in tx.paint], [0x010000, 0x01ff00, 0x01ff05, 0x020000])
        self.assertEqual(compose(128, 32, ()).paint, ())
        for failed in (
            [Layer(0, 1, 0, 0, 16, 16)], [Layer(1, 1, 0, 0, 16, 16)],
            [layers[0], layers[0]], [layers[1]], [layers[1], layers[0]],
            [*layers, Layer(8, 3, 4, 5, 60, 40, 2, 0)],
            [*layers, Layer(8, 3, 4, 5, 6, 7, 3, 0)],
            [Layer(9, 7, 1 << 60, 5, (1 << 64)-2, 2)],
        ):
            with self.assertRaises(PermissionError):
                compose(128, 64, failed)
        for layer in (Layer(2, 2, -5, 0, 10, 10), Layer(2, 4, 0, 0, 1.5, 2)):
            with self.assertRaises(ValueError):
                compose(128, 64, [layer])

    def test_stacking(self):
        rng = random.Random(420)
        for n in range(1, 33):
            layers = [Layer(i+2, z, rng.randrange(128), rng.randrange(128),
                            rng.randrange(1, 128), rng.randrange(1, 128))
                      for i, z in enumerate(rng.sample(range(1, 256), n))]
            by_z = sorted(layers, key=lambda v: v.z)
            for _ in range(20):
                x, y = rng.randrange(256), rng.randrange(256)
                tx = compose(256, 256, layers, pointer=(x, y))
                oracle = next((v.owner for v in reversed(by_z)
                               if v.x <= x < v.x+v.width and v.y <= y < v.y+v.height), None)
                self.assertEqual([v.owner for v in tx.paint], [v.owner for v in by_z])
                self.assertEqual(tx.hit and tx.hit.owner, oracle)


if __name__ == "__main__":
    unittest.main(verbosity=2)
