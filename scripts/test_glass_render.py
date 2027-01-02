"""Replay command buffers through Vello compute and Vesper's KMS queue."""
import struct
import unittest
import zlib

from display import Plane
from glass_render import COMMAND, HEADER, Path2D, Scene, Renderer, command, png


class Frames(unittest.TestCase):
    def test_order(self):
        scene = Scene(67, 71)
        scene.rect(67, 1, 4, 6, "ffffff")
        scene.rect(-2, 4, 4, 4, "00ffff")
        scene.path(Path2D().move(-200, 0).cubic(-201, 8, -190, -6, -202, -2)
                   .line(-250, 0).close(), "ffffff")
        with scene.clip(2, 3, 6, 9):
            scene.label(0.5, 8, "α", "aabbcc")
            scene.label(62, 59, "β!", "eebbcc", font=2)
            with self.assertRaises(ValueError):
                scene.finish()
        batch = scene.finish()
        self.assertEqual((batch.submitted, batch.culled), (5, 6))
        self.assertEqual(HEADER.unpack_from(batch.packet), (b"NVG1", 67, 71, 5, 5, 0x101620ff))
        ops = [row[0] for row in COMMAND.iter_unpack(batch.packet[HEADER.size:-5])]
        self.assertEqual(ops, [1, 9, 11, 13, 10])
        self.assertEqual(batch.packet[-5:].decode(), "αβ!")

    def test_embedded_layers(self):
        from contextlib import ExitStack
        frame, page = Scene(32, 16), Scene(32, 16)
        with page.clip(1, 1, 30, 14):
            page.label(1, 11, "test", "ffffff")
            with self.assertRaises(ValueError):
                frame.extend(page)
        with ExitStack() as stack:
            for _ in range(15):
                stack.enter_context(frame.clip(0, 0, 32, 16))
            frame.extend(page)
            with frame.clip(0, 0, 32, 16), self.assertRaises(ValueError):
                frame.extend(page)
        self.assertTrue(frame.finish().packet.endswith(b"test"))
        with page.clip(0, 0, 32, 16), self.assertRaises(ValueError):
            page.extend(frame)

    def test_runs(self):
        page, frame = Scene(67, 71), Scene(67, 71)
        page.label(0, 8, "a", 0)
        page.glyphs(2, 11, [(1, -.5, 1), (45, 13.25, -3)], 0, font=2)
        page.label(0, 19, "c", 0)
        with self.assertRaises(ValueError):
            frame.extend(page, max_text=3)
        frame.extend(page, max_text=4)
        batch = frame.finish()
        self.assertEqual(batch.submitted, 3)
        self.assertEqual(COMMAND.unpack_from(batch.packet, HEADER.size+COMMAND.size),
                         (17, 0, 512, 2816, 14*256, 0, 2, 0, 0, 0))
        self.assertTrue(batch.packet.endswith(b"a"+struct.pack("<IiiIii", 1, -128, 256, 45, 3392, -768)+b"c"))
        page = Scene(67, 71)
        for _ in range(4):
            page.glyphs(0, 8, [(0, 0, 0)]*16384, 0)
        with self.assertRaises(ValueError):
            page.glyphs(0, 8, [(0, 0, 0)], 0)
        with self.assertRaises(ValueError):
            frame.extend(page)
        self.assertEqual(frame.finish(), batch)

    def test_bounds(self):
        scene = Scene(3, 3)
        for invalid in (
            lambda: Scene(0, 1), lambda: Scene(3.5, 1), lambda: Scene(4097, 3),
            lambda: scene.label(1, 1, "\033[0m", "100e11"),
            lambda: scene.label(1, 1, "a"*262145, "100e11"),
            lambda: scene.label(1, 3, "abc", "gggggg"),
            lambda: scene.glyphs(1, 1, [], 0),
            lambda: scene.glyphs(1, 1, [(2, 0, 0)]*16385, 0),
            lambda: scene.glyphs(1, 1, [(2, 0, 0)], 0, font=3),
            lambda: scene.glyphs(1, 1, [(65536, 0, 0)], 0),
            lambda: scene.glyphs(1, 1, [(1, 0, float("inf"))], 0),
            lambda: scene.glyphs(1, 1, [(1, 0, -32769)], 0),
            lambda: scene.rect(0, 0, 1, 0, "ffffff"),
            lambda: scene.rect(0, 0, float("nan"), 4, "ffffff"),
            lambda: Path2D().line(0, 1),
            lambda: scene.path(Path2D().move(1, 1).line(3, 3), 0, stroke=513),
        ):
            with self.assertRaises(ValueError):
                invalid()
        self.assertEqual(scene.finish().submitted, 0)
        with self.assertRaises(ValueError):
            png(33, 44, b"")

    def test_capture(self):
        buf = png(1, 2, b"abcdefgh")
        self.assertEqual(buf[:8], b"\x89PNG\r\n\x1a\n")
        chunks = {}
        offset = 8
        while offset < len(buf):
            length, kind = struct.unpack_from(">I4s", buf, offset)
            payload = buf[offset+8:offset+8+length]
            checksum, = struct.unpack_from(">I", buf, offset+8+length)
            self.assertEqual(zlib.crc32(kind+payload), checksum)
            chunks[kind] = payload
            offset += 12+length
        self.assertEqual(list(chunks), [b"IHDR", b"IDAT", b"IEND"])
        self.assertEqual(zlib.decompress(chunks[b"IDAT"]), b"\0abcd\0efgh")


class Compute(unittest.TestCase):
    @staticmethod
    def pixel(data, width, x, y):
        offset = (y*width+x)*4
        return data[offset:offset+4].hex()

    def test_linux_provenance(self):
        from wayland_bridge import HEADER, XRGB, frame_scene, import_frame
        with Renderer() as render:
            for w, h in ((1, 1), (250, 17)):
                packet = HEADER.pack(11, w, h, XRGB, 0, 0, 0)
                width, height = w+16, h+48
                margin = []
                for pixel in (b"\x00\x00\xff\x00", b"\xff\x00\x00\xff"):
                    view = import_frame(packet+pixel*(w*h), 8)
                    batch = frame_scene(view)
                    self.assertEqual((batch.width, batch.height), (width, height))
                    buf = bytearray(width*height*4)
                    render.draw(batch, buf)
                    self.assertEqual(self.pixel(buf, width, 0, height-1), "f4ac51ff")
                    for y in range(40, h+40):
                        start = (y*width+8)*4
                        self.assertEqual(buf[start:start+w*4], view.rgba[:w*4])
                        buf[start:start+w*4] = bytes(w*4)
                    margin.append(buf)
                self.assertEqual(*margin)

    def test_media(self):
        packet = struct.pack("<4sIIHH", b"NDF1", 3, 2, 1, 0)+bytes.fromhex("19ca4fff")*6
        page, scene = Scene(60, 42), Scene(60, 42)
        for i in range(16):
            bad = bytearray(packet)
            bad[i] ^= 1
            with self.assertRaises(ValueError):
                page.image(0, 0, bytes(bad))
        for bad in (packet[:-1], packet+b"x", bytearray(packet), b""):
            with self.assertRaises(ValueError):
                page.image(0, 0, bad)
        with self.assertRaises(ValueError):
            page.image(0, 0, packet, width=0)
        page.label(0, 8, "A", "ffffff", size=8)
        with page.clip(10, 8, 33, 18):
            page.image(4, 4, packet, width=47, height=29)
        scene.extend(page, max_text=1)
        scene.label(1, 40, "B", "ffffff", size=8)
        batch = scene.finish()
        self.assertTrue(batch.packet.endswith(b"A"+packet+b"B"))
        with Renderer() as renderer:
            rgba = bytearray(60*42*4)
            renderer.draw(batch, rgba)
            self.assertEqual(self.pixel(rgba, 60, 33, 16), "19ca4fff")
            for x, y in [(8, 16), (20, 28), (46, 17)]:
                self.assertEqual(self.pixel(rgba, 60, x, y), "101620ff")

    def test_positioned(self):
        with Renderer() as render:
            for face in range(3):
                # Moving the origin and compensating inside a run must
                # produce an identical raster, including off-baseline ink.
                pixels = []
                for x, y in [(0, 0), (7, -8)]:
                    scene = Scene(64, 48, "000000")
                    scene.glyphs(4+x, 28+y, [(36, -x, -y), (39, 24-x, 6-y)], "ffffff", size=22, font=face)
                    buf = bytearray(64*48*4)
                    render.draw(scene.finish(), buf)
                    self.assertGreater(sum(bool(p) for p in buf[::4]), 50)
                    pixels.append(buf)
                self.assertEqual(*pixels)

    def test_unknown_glyph(self):
        scene = Scene(64, 48)
        scene.glyphs(2, 28, [(65535, 0, 0)], "ffffff")
        with self.assertRaises(RuntimeError), Renderer() as render:
            render.process.stdin.write(scene.finish().packet)
            self.assertEqual(render.process.stdout.read(1), b"")
            self.assertNotEqual(render.process.wait(timeout=15), 0)

    def test_scanout(self):
        with Renderer() as render, Plane(77, 53) as plane:
            for k in range(4):
                scene = Scene(77, 53, "101620")
                with scene.clip(8, 4, 53, 43):
                    scene.rect(0, 0, 77, 53, "003040")
                    scene.rect(10+k*8, 10, 7, 12, "30ddef")
                    scene.path(Path2D().move(44, 8).line(59, 8).line(51, 23).close(), "fffefe")
                    scene.path(Path2D().move(45, 29).quadratic(54, 21, 60, 30), "0abcca", stroke=2)
                    scene.label(12, 40, "Ves", "ffffff", font=k%3)
                batch = scene.finish()
                out = []
                receipt = plane.present(lambda pixels: render.draw(batch, pixels),
                                        lambda pixels: out.append(bytes(pixels)))
                self.assertEqual(receipt.serial, k+1)
                image, = out
                for x, y, expected in [(4, 12, "101620ff"), (74, 35, "101620ff"),
                                       (11+k*8, 14, "30ddefff"), (51, 11, "fffefeff"),
                                       (53, 44, "003040ff"), (20, 52, "101620ff")]:
                    self.assertEqual(self.pixel(image, 77, x, y), expected)
                ink = [self.pixel(image, 77, x, y) for y in range(29, 42) for x in range(12, 37)]
                self.assertGreater(len(set(ink)), 20)
            for dimensions in ((1, 1), (127, 159), (256, 120)):
                w, h = dimensions
                pixels = bytearray(w*h*4)
                render.draw(Scene(w, h, "112233").finish(), pixels)
                self.assertEqual(pixels, b"\x11\x22\x33\xff"*(w*h))

    def test_invalid_command(self):
        # Feed an untrusted record directly to the driver. No partial frame
        # may be accepted even if the sender ignores the encoder's bounds.
        with self.assertRaises(RuntimeError), Renderer() as render:
            message = HEADER.pack(b"NVG1", 2, 2, 1, 0, 0)+command(10, 0)
            render.process.stdin.write(message)
            self.assertEqual(render.process.stdout.read(1), b"")
            self.assertNotEqual(render.process.wait(timeout=15), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
