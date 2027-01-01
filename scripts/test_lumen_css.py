import unittest

from lumen_css import MAX_STYLE, Invalid, chain, compute, pixels
from lumen_html import document


def style(body, sheet=""):
    page = document(22, f"<style>{sheet}</style>{body}".encode())
    return compute(page.head)


class CSS(unittest.TestCase):
    def test_specificity(self):
        source = '<section><h2 id="a" class="blue now" style="color:yellow">Hello</h2></section>'
        sheet = """
            #a {color:#fff; font-size:30px}
            h2.now {color:red !important; font-size:15px; font-weight:400}
            .blue {color:green; font-size:25px; font-weight:bold}
            section > h2 {background-color:rgb(1,2,3)}
            section .blue.now {padding:1em 2px 3px; padding-right:4px}
        """
        title, text = style(source, sheet)[-2:]
        self.assertEqual(title.padding, (30, 4, 3, 2))
        self.assertEqual(title.background, "010203ff")
        self.assertEqual((text.color, text.size, text.bold), ("ff0000ff", 30, False))
        self.assertEqual(text.padding, (0,)*4)
        self.assertEqual(style(source, sheet.replace("!important", ""))[-1].color, "ffff00ff")
        important = source.replace("yellow", "yellow !important")
        self.assertEqual(style(important, sheet)[-1].color, "ffff00ff")

    def test_relations(self):
        source = '<div><p><i>A</i></p><article><p><i>B</i></p></article></div><p>C</p>'
        sheet = """
            div > p {color:#a00}
            div p > i {font-size:2em}
            div article p {color:#0a0}
            article {display:grid; gap: 10px; grid-template-columns: repeat(3, 1fr)}
        """
        result = style(source, sheet)
        self.assertEqual(result[-7].color, "aa0000ff")
        self.assertEqual(result[-3].color, "00aa00ff")
        self.assertEqual(result[-1].color, "243142ff")
        self.assertEqual((result[-7].size, result[-3].size, result[-1].size), (32, 32, 16))
        self.assertEqual((result[-6].display, result[-6].gap, result[-6].columns), ("grid", 10, 3))
        self.assertFalse(chain("a > > b"))
        self.assertFalse(chain("p:visited"))

    def test_value_limits(self):
        self.assertEqual(pixels("50%", 18, 151), 76)
        self.assertEqual(pixels("4rem", 32), 64)
        self.assertEqual(pixels("8000em", 32), 16384)
        self.assertEqual(pixels("0", 32), 0)
        self.assertEqual(pixels("5vw", 32, default=11), 11)
        for i, expected in enumerate(((1, 1, 1, 1), (1, 2, 1, 2), (1, 2, 3, 2), (1, 2, 3, 4)), 1):
            sheet = "div{margin:"+" ".join(str(x)+"px" for x in range(1, i+1))+"}"
            self.assertEqual(style("<div/>", sheet)[-1].margin, expected)
        data = style('<script>noop()</script><div hidden/><p/>', """
            @import "https://unbound.example";
            * {display:flex; background:url(https://unbound.example/img)}
        """)
        self.assertEqual(data[-4].display, "none")
        self.assertEqual(data[-2].display, "none")
        self.assertEqual(data[-1].display, "flex")
        self.assertEqual(data[-1].background, "")
        with self.assertRaises(Invalid):
            style("<p/>", "a"*(MAX_STYLE+1))
        with self.assertRaises(Invalid):
            style("<p/>", "p{color:red}"*513)
        with self.assertRaises(Invalid):
            style("<p/>", "".join(f"tag{i}{{color:red}}" for i in range(257)))

    def test_parallel(self):
        body = "<div>"+"<p class='word'>One</p><span>Two</span>"*1024+"</div>"
        result = style(body, ".word {color:magenta} div > span {color:cyan}")
        for i in range(1024):
            self.assertEqual(result[5+4*i].color, "ff00ffff")
            self.assertEqual(result[7+4*i].color, "00ffffff")


if __name__ == "__main__":
    unittest.main(verbosity=2)
