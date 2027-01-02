"""Exercise the compiled boundary for GPU requests and completion receipts."""
from struct import pack
from types import SimpleNamespace as Obj
import unittest

from aegis_oci import BOM
from gpu_grant import AD102, AGX, Grant


def image(gpu, fuel=1 << 20, tier=2, request=None):
    root = bytes(range(32))
    return Obj(gpu=gpu, root=root, pkg=Obj(manifest=Obj(root=root[::-1])),
               cbom=BOM.pack(root[:16], 128, fuel, tier, gpu if request is None else request, 0))


def request(op, n, seq=1):
    return pack("<4sIII", b"NGP1", seq, op, n)


class Grants(unittest.TestCase):
    def test_issuer(self):
        for dev in (AD102, AGX):
            for other in (0, 3-dev, 3):
                with self.assertRaises(ValueError):
                    Grant(image(dev, request=other), 3, 3, 8, 77)
            with self.assertRaises(ValueError):
                Grant(image(dev, tier=1), 3, 3, 8, 77)
        for fields in ((AD102, 0, 1, 2, 9), (AD102, 1, 0, 8, 9), (AD102, 1, 1, 0, 9),
                       (AD102, 1, 1, 1 << 20, 9), (AGX, 7, 8, 2, 3), (AGX, 64, 64, 8, 9),
                       (AGX, 1, 1, 256, 3), (AGX, 1, 1, 0, 0)):
            with self.assertRaises(ValueError):
                Grant(image(fields[0]), *fields[1:])

    def test_shapes(self):
        for dev, width, rows in ((AD102, 1024, 22), (AGX, 4096, 32)):
            g = Grant(image(dev), 2, 2, 9, 5)
            self.assertEqual(g.shape(request(1, width)), (4*width, 4*width))
            self.assertEqual(g.shape(request(2, rows)), (8*rows*rows, 4*rows*rows))
            for q in (request(1, 0), request(1, width+1), request(2, rows+1), request(3, 1),
                      request(1, 0xffffffff), bytes(16), request(1, 2, 2), request(1, 2)[:-1]):
                with self.assertRaises(ValueError):
                    g.shape(q)
            for length in (0, 7, 9):
                with self.assertRaises(ValueError):
                    g.begin(request(1, 2)+bytes(length))

    def test_binding(self):
        for device, stamp in ((AD102, 1), (AGX, 256)):
            g = Grant(image(device), 3, 3, 1, 5)
            packet = request(2, 4)+bytes(128)
            self.assertEqual(g.begin(packet), 1)
            with self.assertRaises(ValueError):
                g.begin(packet)
            with self.assertRaises(ValueError):
                g.complete(stamp+1, 64)
            with self.assertRaises(ValueError):
                g.complete(stamp, 128)
            ack = g.key+pack("<QQ", 1, stamp)
            for i in range(8):
                stale = bytearray(ack)
                stale[i*8] ^= 1
                self.assertEqual(g.driver.call("complete", g.state, bytes(stale), g.identity, 64), 0)
            self.assertEqual(g.driver.call("complete", g.state, ack, g.identity[::-1], 64), 0)
            g.complete(stamp, 64)
            with self.assertRaises(ValueError):
                g.complete(stamp, 64)
            with self.assertRaises(ValueError):
                g.begin(packet)
            g.retire()
            with self.assertRaises(ValueError):
                g.begin(request(2, 4, 2)+bytes(128))

    def test_cancel(self):
        g = Grant(image(AGX), 3, 3, 0, 1)
        g.begin(request(1, 1)+bytes(4))
        g.retire()
        with self.assertRaises(ValueError):
            g.complete(256, 4)
        with self.assertRaises(ValueError):
            g.retire()

    def test_budgets(self):
        g = Grant(image(AGX, 64), 2, 2, 0, 5)
        g.begin(request(2, 4)+bytes(128))
        g.complete(256, 64)
        with self.assertRaises(ValueError):
            g.shape(request(1, 1, 2))
        for width, count in ((1, 1024), (4096, 256)):
            g = Grant(image(AGX, 1 << 24), 2, 2, 0, 5)
            for i in range(1, count+1):
                self.assertEqual(g.begin(request(1, width, i)+bytes(width*4)), i)
                g.complete(i*256, width*4)
            with self.assertRaises(ValueError):
                g.shape(request(1, 1, count+1))


if __name__ == "__main__":
    unittest.main()
