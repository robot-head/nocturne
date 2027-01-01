import unittest

from glass_manager import Rect
from glass_render import Scene
from lumen_flow import Invalid, Page, advance
from lumen_html import document


def make(text, width=400):
    return Page(document(11, text.encode()), width)


class Flow(unittest.TestCase):
    def test_text(self):
        p = make("<title>Example</title><p>One <a id='a' href='/two'>two</a> three</p>"
                 "<p hidden>not visible</p><pre>  A\n B</pre>")
        self.assertEqual(p.title, "Example")
        self.assertEqual(p.text(), "One two three\n  A\n B")
        anchor = next(f for f in p.fragments if f.anchor)
        self.assertEqual(p.href(anchor.box.x, anchor.box.y), "/two")
        self.assertEqual(p.href(0, 0), "")
        self.assertEqual(p.anchor_y("a"), anchor.box.y)
        self.assertEqual(p.anchor_y("bad"), 0)
        self.assertEqual(p.reflow(400), 0)
        height = p.height
        self.assertGreater(p.reflow(45), 0)
        self.assertGreater(p.height, height)
        self.assertTrue(advance("W", 22) > advance("i", 22))
        self.assertEqual(advance("W", 22, 2), advance("i", 22, 2))
        with self.assertRaises(Invalid):
            p.reflow(0)

    def test_distribution_and_mutation(self):
        page = make('<section style="display:grid; grid-template-columns:repeat(2,1fr); gap:10px">'
                    '<div>A</div><div>B</div><div>C</div></section>', 310)
        g = lambda i: page.boxes.read(page.head.ref(i))
        self.assertEqual(g(3), (0, 0, 150, 24))
        self.assertEqual(g(5), (160, 0, 150, 24))
        self.assertEqual(g(7), (0, 34, 150, 24))
        page.doc.update(page.head.ref(2), attrs=(("style", "display:flex;gap:5px"),))
        self.assertEqual(page.reflow(310), 8)
        self.assertEqual(g(3), (0, 0, 100, 24))
        self.assertEqual(g(5), (105, 0, 100, 24))
        self.assertEqual(g(7), (210, 0, 100, 24))
        self.assertEqual(page.height, 24)

    def test_wrapping(self):
        p = make("<div style='width:100%;padding:4px'>"+("x"*16384)+"</div>", 128)
        self.assertEqual(p.text().replace("\n", ""), "x"*16384)
        self.assertTrue(all(f.box.x+f.box.w <= 125 for f in p.fragments))
        for scroll in (0, 60, p.height-110):
            scene = Scene(150, 150)
            p.paint(scene, Rect(10, 10, 128, 100), scroll)
            self.assertLessEqual(scene.finish().submitted, 9)

    def test_frames(self):
        p = make('<body><p style="background:#123;color:#fff">Text</p>'
                 '<iframe src="/child" width="75%" height="95"></iframe></body>', 416)
        self.assertEqual(len(p.frames), 1)
        frame, = p.frames
        self.assertEqual(frame.url, "/child")
        self.assertEqual(frame.box, Rect(8, 52, 300, 95))
        self.assertNotIn("child", p.text())
        scene = Scene(440, 201)
        p.paint(scene, Rect(10, 0, 416, 180))
        self.assertIn(b"Text", scene.finish().packet)
        self.assertTrue(p.reflow(216))
        self.assertEqual(p.frames[0].box.w, 150)


if __name__ == "__main__":
    unittest.main(verbosity=2)
