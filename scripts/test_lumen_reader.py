"""Compare the authority-free reader with independent layout fixtures."""
import random
import textwrap
import unittest

import local_library


class Reader(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = local_library.load("lumen/reader", "reader", {"layout": ["bytes", "u64", "buffer"]},
                                        ("lumen/view", "lumen/html", "folio/metrics"))

    def layout(self, source, page=1, capacity=1376):
        data = bytearray(b"\xff"*capacity)
        n = self.reader.call("layout", source, page, data)
        size = n & 65535
        pages = n >> 16
        self.assertLessEqual(size, capacity)
        if pages:
            self.assertLessEqual(pages, 256)
            self.assertEqual(data[size:], b"\xff"*(capacity-size))
            if page > pages:
                self.assertEqual(size, 0)
            else:
                self.assertRegex(bytes(data[:size]), rb"\A(?:[\1-\6][ -~]{0,84}\n){1,16}\Z")
                if page < pages:
                    self.assertEqual(data[:size].count(10), 16)
        return pages, bytes(data[:size])

    def test_roles(self):
        html = (b"<!DOCTYPE html><HTML><head>omit<title>Vesper</TITLE></head><body>"
                b"<h1>Evening   <em>star</em></h1><ul><li>A</li><li>B</li></ul>"
                b"<blockquote><p>Sky<br/>Light</p></blockquote><pre> let x\r\n  = 42</pre>"
                b"<p><a href='/more'>Read</a> <img src='/x' alt='more &amp; more'></p>"
                b"</body></html>")
        self.assertEqual(self.layout(html), (1, b"\2Vesper\n\3Evening star\n\4A\n\4B\n"
                                           b"\5Sky\n\5Light\n\6 let x\n\6  = 42\n\1Read more & more\n"))

    def test_silent(self):
        html = (b"<p>start</p><!--marker--><SCRIPT>if(x<y){go();}</script><style>.x{}</style>"
                b"<iframe src='/frame'><p>follow</p></iframe><svg><text>X</text></svg>"
                b"<object>object</object><template>fragment</template>"
                b"<section HIDDEN><h1>title</h1><p>secret</p></section><p>end</p>")
        self.assertEqual(self.layout(html), (1, b"\1start\n\1end\n"))
        self.assertEqual(self.layout(b""), (1, b"\1\n"))

    def test_glyphs(self):
        self.assertEqual(self.layout("<p>é🌔 &lt;&gt; &amp; &quot;&apos; &#65;&#x42;"
                                     "&#x1F314; &amp;amp; &unknown; <b>inline</b>.</p>".encode()),
                         (1, b"\1?? <> & \"' AB? &amp; &unknown; inline.\n"))
        self.assertEqual(self.layout(b"\x1b[2J\x00\x7f&#27;"), (1, b"\1?[2J???\n"))
        self.assertEqual(self.layout(b"&lt;script&gt;x&lt;/script&gt;"), (1, b"\1<script>x</script>\n"))

    def test_paging(self):
        html = b"".join(b"<p>line "+str(i).encode()+b"</p>" for i in range(49))
        for page in range(1, 6):
            expected = b"".join(b"\1line "+str(i).encode()+b"\n"
                                for i in range(16*(page-1), min(16*page, 49)))
            self.assertEqual(self.layout(html, page), (4, expected))
        data = b"x"*4096
        self.assertEqual(self.layout(data), (4, (b"\1"+b"x"*84+b"\n")*16))
        self.assertEqual(self.layout(data, 4), (4, b"\1"+b"x"*64+b"\n"))
        self.assertEqual(self.layout(b"<pre>"+b"\n"*4085+b"</pre>", 256), (256, b"\6\n"*5))

    def test_reject_whole_input(self):
        for html in [b"\xf0\x91\x8f", b"\xc0\xaf", b"<p>text</a>", b"<div>text", b"<script>open",
                     b"a"*4097, b"<x>"*65+b"</x>"*65, b"<br/>"*513,
                     b"<p>safe</p>"*18+b"<broken>", b"<long-element></long-elemena>"]:
            with self.subTest(source=html[:16]):
                self.assertEqual(self.layout(html), (0, b""))
        for page, width in [(0, 1376), (257, 1376), (1, 1375), (1, 1377)]:
            self.assertEqual(self.layout(b"sky", page, width), (0, b""))
        self.assertEqual(self.layout(b"<x>"*64+b"</x>"*64), (1, b"\1\n"))
        self.assertEqual(self.layout(b"<br/>"*512, 32), (32, b"\1\n"*16))

    def test_word_wrap(self):
        rng = random.Random(4201)
        for _ in range(100):
            words = [chr(97+i%26)*rng.randint(1, 50) for i in range(rng.randint(2, 75))]
            source = " \n  ".join(words).encode()
            lines = textwrap.wrap(" ".join(words), width=84)
            pages = (len(lines)+15)//16
            for index in range(pages):
                target = b"".join(b"\1"+line.encode()+b"\n" for line in lines[16*index:16*index+16])
                self.assertEqual(self.layout(source, index+1), (pages, target))


if __name__ == "__main__":
    unittest.main(verbosity=2)
