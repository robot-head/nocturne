"""PDF worker, Vesper frame bounds, WorkspaceDoc pins and tiled media."""
from pathlib import Path
import random
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from glass_desktop import Desktop, LUMEN, LOUPE
from loupe import Ink, decode, engine, read
from lumen_media import MAX_FRAME
from oxbow import Volume, format_volume
from test_glass_desktop import options


def pdf():
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R 5 0 R] /Count 2 >>"]
    for i, color in ((4, "1 0 0"), (6, "0 0 1")):
        objects.append((f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 50] "
                        f"/Resources << >> /Contents {i} 0 R >>").encode())
        stream = f"{color} rg 0 0 100 50 re f\n".encode()
        objects.append(f"<< /Length {len(stream)} >>\nstream\n".encode()+stream+b"endstream")
    data = bytearray(b"%PDF-1.4\n")
    refs = []
    for i, obj in enumerate(objects, 1):
        refs.append(len(data))
        data += f"{i} 0 obj\n".encode()+obj+b"\nendobj\n"
    offset = len(data)
    data += b"xref\n0 7\n0000000000 65535 f \n"
    for v in refs:
        data += f"{v:010d} 00000 n \n".encode()
    data += b"trailer\n<< /Size 7 /Root 1 0 R >>\nstartxref\n"
    return bytes(data+str(offset).encode()+b"\n%%EOF\n")


def image(n):
    return struct.pack("<4sIIHH", b"NDF1", n, n, 1, 0)+b"\x28\xbe\xee\xff"*(n*n)


class Viewer(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(TemporaryDirectory()))

    def test_pages(self):
        data = pdf()
        for page, color in ((1, "ff0000ff"), (2, "0000ffff")):
            count, w, h, packet = decode("PDF", data, page)
            self.assertEqual((count, w, h), (2, 1024, 512))
            self.assertEqual(packet[16:20].hex(), color)
        for page, bad in ((1, b"%PDF-"), (1, b"oops"), (0, data), (3, data), (4097, data)):
            with self.assertRaises(ValueError):
                decode("PDF", bad, page)

    def test_frames(self):
        packet = image(1024)
        self.assertEqual(len(packet), MAX_FRAME)
        self.assertIs(decode("NDF1", packet, 1)[3], packet)
        for bad in (packet+b"x", packet[:16], packet[1:], b"bad", b"other header!!!!"+packet[16:]):
            with self.assertRaises(ValueError):
                decode("NDF1", bad, 1)
        for n in (0, 2):
            with self.assertRaises(ValueError):
                decode("NDF1", packet, n)

    def test_geometry(self):
        rng = random.Random(42)
        core = engine()
        for _ in range(500):
            w, h = (rng.randrange(1, 16385) for _ in range(2))
            x, y = rng.randrange(w), rng.randrange(h)
            z = core.call("pin", 9, w, h, x, y)
            self.assertEqual(core.call("place", z, 9, w, h)-1, (x << 32)+y)
            self.assertEqual(core.call("place", z, 10, w, h), 0)

    def test_replicas(self):
        path = self.work/"notes.nwdoc"
        a = Ink(b"one", 2, path)
        b = Ink(b"one", 2, path)
        k = a.add(1, 10, 20, 5, 8, 1)
        other = b.add(2, 7, 9, 0, 0, 3)
        self.assertEqual(len(b.pins), 2)
        self.assertEqual(list(a.visible(1, 10, 20)), [(k, 5, 8, 1)])
        a.remove(k)
        b.sync()
        self.assertEqual(a.pins, b.pins)
        self.assertEqual(list(a.visible(2, 480, 720)), [(other, 0, 0, 3)])
        self.assertEqual(Ink(b"one", 2, path).pins, b.pins)
        with self.assertRaises(ValueError):
            Ink(b"another file", 2, path)
        alt = self.work/"link"
        alt.symlink_to(path)
        with self.assertRaises(OSError):
            read(alt, 1 << 20)
        path.write_bytes(b"invalid")
        with self.assertRaises(ValueError):
            b.add(2, 7, 9, 1, 1, 2)
        self.assertEqual(b.pins, a.pins)
        self.assertEqual(path.read_bytes(), b"invalid")

    def test_desktop(self):
        args = options()
        args.loupe, args.ink = self.work/"sheet.pdf", self.work/"review"
        data = pdf()
        args.loupe.write_bytes(data)
        desk = self.enterContext(Desktop(args, 1000, 688))
        view = desk.apps[LOUPE]
        self.assertEqual(desk.desk.front, LOUPE)
        view.poll(wait=True)
        desk.scene().finish()
        r = view.paper
        desk.key("p")
        x, y = r.x+r.w//2, r.y+r.h//2
        desk.pointer("down", x, y)
        desk.pointer("up", x, y)
        self.assertEqual(len(view.ink.pins), 1)
        desk.key("+")
        desk.scene().finish()
        self.assertGreater(view.paper.w, r.w)
        desk.key("right")
        view.poll(wait=True)
        desk.resize(640, 440)
        desk.scene().finish()
        self.assertEqual(view.number, 2)
        self.assertFalse(list(view.ink.visible(2, 1024, 512)))
        self.assertEqual(args.loupe.read_bytes(), data)
        self.assertEqual(len(Ink(data, 2, args.ink).pins), 1)

    def test_directory(self):
        args = options()
        args.image, args.cwd = self.work/"vol", "demo"
        format_volume(args.image)
        with Volume(args.image) as volume:
            volume.mkdir("demo")
            volume.write("demo/blue.ndf", image(4))
        args.app = "cartograph"
        d = self.enterContext(Desktop(args, 1120, 780))
        d.key("return")
        self.assertEqual(d.desk.front, LOUPE)
        view = d.apps[LOUPE]
        view.poll(wait=True)
        self.assertEqual(view.frame, image(4))
        self.assertIsNone(view.path)

    def test_composite_budget(self):
        d = self.enterContext(Desktop(options(), 1420, 880))
        d.show(LOUPE)
        view = d.apps[LOUPE]
        view.load("large.ndf", image(1024))
        view.poll(wait=True)
        d.show(LUMEN)
        def foreground(scene, r, *_):
            scene.image(r.x, r.y, image(2))

        with patch.object(d.apps[LUMEN], "paint", side_effect=foreground):
            first = d.scene()
            self.assertEqual(first.image_bytes, len(image(2)))
            self.assertEqual(d._held, {LOUPE})
            view.mark = True
            paper = view.paper
            d.pointer("down", paper.x+8, paper.y+8)
            d.pointer("up", paper.x+8, paper.y+8)
            self.assertFalse(view.ink.pins)
            second = d.scene()
            self.assertEqual(second.image_bytes, MAX_FRAME)
            self.assertEqual(d._held, {LUMEN})
            second.finish()


if __name__ == "__main__":
    unittest.main(verbosity=2)
