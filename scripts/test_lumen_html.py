import unittest

from unittest.mock import patch

import local_library
from lumen_html import (COUNT, EVENT, LIMIT, Invalid, MAX_INPUT, _event_ranges,
                        document, parse, tokens)


def tokenizer():
    # Independent, in-process invocation for differential testing only.
    return local_library.load("lumen/html", "html", {"tokenize": ("bytes", "word_buffer")})


class Markup(unittest.TestCase):
    def test_html(self):
        html = (b'\xef\xbb\xbf<!DOCTYPE html><!-- Sky --><HTML lang=en><head>'
                b'<TITLE>Hello &amp; <moon></Title><style>div{color:#123}</style></head>'
                b'<body><p class="view" hidden>Night &#x1f319;<br/>Text</p>'
                b'<iframe src="/child"></iframe><hr></body></HTML>')
        head = document(3, html).head
        self.assertEqual(head.rows[1].attr("lang"), "en")
        self.assertEqual(head.rows[4].text, "Hello & <moon>")
        self.assertEqual(head.rows[6].text, "div{color:#123}")
        self.assertEqual(head.rows[8].attrs, (("class", "view"), ("hidden", "")))
        self.assertEqual(head.text(head.ref(9)), "Night 🌙Text")
        self.assertEqual([r.tag for r in head.rows[-2:]], ["iframe", "hr"])
        self.assertEqual(head.links[-2].children, 0)
        self.assertEqual(head.rows[-2].attr("src"), "/child")

    def test_no_active_content(self):
        page = parse(b'<ScRipt>if (a<b) { x="&amp;"; }</ScRiPt><div title="a > b &amp;">ok</div>')
        self.assertEqual(page[2].text, 'if (a<b) { x="&amp;"; }')
        self.assertEqual(page[3].attr("title"), "a > b &")
        self.assertEqual(page[4].text, "ok")
        plain = document(9, b"<script>literal", "text/plain").head
        self.assertEqual(plain.rows[-1].text, "<script>literal")

    def test_optional_ends(self):
        page = parse(b"<p>Alpha<p>Beta<ul><li>One<li>Two</ul>")
        self.assertEqual([row.parent for row in page], [0, 1, 2, 1, 4, 1, 6, 7, 6, 9])
        page = parse(b"<table><tbody><tr><td>One<td>Two<tr><td>Three</table>")
        self.assertEqual([r.tag for r in page].count("tr"), 2)
        for bad in (b"<table>A<td>B</td>C</table>", b"<!--><div>--<!-->", b"<a><p></a>"):
            with self.assertRaises(Invalid):
                parse(bad)
        plain = parse(b"<PLAINTEXT></plaintext>&amp;<a href=x>link")
        self.assertEqual(plain[-1].text, "</plaintext>&amp;<a href=x>link")
        self.assertFalse(any(row.tag == "a" for row in plain))

    def test_confined_ranges(self):
        reference = tokenizer()
        for data in (b"", b"<!--quiet-->", "<a href='🌙'>夜</a>".encode(),
                     b"<title></title><input hidden required v=''><script>x</script>",
                     b"<br>"*LIMIT, b"x"*MAX_INPUT):
            records = bytearray(min(LIMIT, len(data)+1)*EVENT.size)
            n = reference.call("tokenize", data, records)
            self.assertGreater(n, 0)
            full = list(EVENT.iter_unpack(memoryview(records)[:(n-1)*EVENT.size]))
            self.assertEqual(list(_event_ranges(data)), full)
        with self.assertRaises(Invalid):
            list(_event_ranges(b"<br>"*(LIMIT+1)))

    def test_invalid_worker_response(self):
        text = EVENT.pack(5, 0, 4, 0, 0)
        for reply in (b"", COUNT.pack(1), COUNT.pack(0)+text,
                      COUNT.pack(2)+2*text, COUNT.pack(1)+EVENT.pack(0, 0, 4, 0, 0),
                      COUNT.pack(1)+EVENT.pack(5, 0, 4, 1, 2),
                      COUNT.pack(1)+EVENT.pack(5, 0, 5, 0, 0),
                      COUNT.pack(1)+EVENT.pack(4, 1, 3, 0, 1),
                      COUNT.pack(1)+EVENT.pack(1, 0, 4, 0, 0),
                      COUNT.pack(1)+EVENT.pack(5, 0, 2, 0, 0)):
            with patch("lumen_html._exchange", return_value=reply), self.assertRaises(Invalid):
                list(tokens("🌙".encode()))

    def test_strict(self):
        for payload in (b"<!ENTITY name>", b"<!--", b"<div><a></div>", b"</x>",
                        b"<x a=1 a=2/>", b"<x a=1 A='v'/>", b"<style>a", b"<s",
                        b"<a b='>'c='c'></a>", b"<tag bad=>", b"<>", b"</>",
                        b"\xff", b"\0", b"<iframe><p></p></iframe>", b"<b>"*70+b"</b>"*70,
                        b"<a href='unclosed>", b"<x "+b"a "*130+b"/>", b"x"*(MAX_INPUT+1)):
            with self.subTest(data=payload[:32]), self.assertRaises(Invalid):
                parse(payload)
        self.assertEqual(tokenizer().call("tokenize", b"<b/>", bytearray(32)), 0)
        self.assertEqual(tokenizer().call("tokenize", b"<a a/>", bytearray(40)), 0)
        self.assertEqual(list(tokens(b"<!--only-->")), [])
        self.assertEqual(len(parse(b"")), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
