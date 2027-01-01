"""Exercise the actual HTML5 + ECMAScript guest and its display boundary."""
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
import unittest

from glass_manager import Rect
from glass_render import COMMAND, HEADER, Scene, Renderer
from lumen_agent import browse
from lumen_dom import Invalid
from lumen_frames import FrameHost, Loader
from lumen_network import Broker
from lumen_origin import Authority, Denied
from lumen_servo import Canvas, Servo
from oxbow import Volume, format_volume
from wallet import Wallet, DIRECTORY, Right
from wasm_plan import MAX_FUEL

APP = b"""<title>Initial</title>
<h1>Night <em>sky</em></h1><p id=n>pending <b id=child>work</b></p>
<a href="https://example.net/">demo</a><iframe src="https://example.net/"></iframe>
<script>
const node = document.getElementById('n');
if (node.textContent !== 'pending work') throw Error();
document.title = 'Asterism';
document.querySelector('#n').textContent = 6 * 7;
if (document.getElementById('child') !== null) throw Error();
document.write(' ' + typeof fetch + ' ' + typeof WebAssembly);
</script>"""


class Guest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = cls.enterClassContext(Servo())

    def text(self, data, width=480):
        page = self.app.page(data, width)
        self.addCleanup(page.close)
        return page.text()

    def test_html5(self):
        text = self.text(b"<b>one<i> two</b> three</i><p>four<p>five &amp; six")
        self.assertEqual(text, "Lumen\none two three\nfour\nfive & six")
        self.assertEqual(self.text(b"<p>A\n<b>B</b>\n C<br>D"), "Lumen\nA B C\nD")
        self.assertEqual(self.text(b"<pre>  one\n two</pre>"), "Lumen\n  one\n two")
        text = self.text(b"<table>A<tr><td>B</td></tr>C</table>")
        self.assertEqual("".join(text.split()), "LumenACB")
        self.assertEqual(self.text(b"before<div>inside</div>after"), "Lumen\nbefore\ninside\nafter")
        self.assertEqual(self.text(b"<main hidden>no</main><script src=x>bad</script>ok"), "Lumen\nok")
        self.assertEqual(self.text("<p>ciel étoilé".encode()), "Lumen\nciel étoilé")

    def test_javascript(self):
        self.assertEqual(self.app.receipt.evidence.closure.controls, 42)
        self.assertEqual(self.text(APP), "Asterism\nNight sky\n42\ndemo undefined undefined")
        script = b"<script>document.body.innerText = Date.now() + ':' + typeof Math.random</script>"
        self.assertEqual(self.text(script), "Lumen\n0:undefined")
        request = pack("<I", 480)+APP
        reply = self.app.dispatch(1, request, 4)
        self.assertTrue(0 < reply.remaining < MAX_FUEL)
        self.assertEqual(reply, self.app.dispatch(1, request, 4))

    def test_limits_and_new_store(self):
        for data in (b"", b"\xff", b"x"*131073, b"<p>"+b"a"*65537,
                     b"<div>"*60, b"<script>for (;;) {}</script>",
                     b"<script>throw Error()</script>", b"<script>1</script>"*9):
            with self.subTest(size=len(data)), self.assertRaises(Invalid):
                self.text(data)
        for width in (0, True, -5, 4097):
            with self.assertRaises(Invalid):
                self.text(b"text", width)
        self.assertEqual(self.text(b"<script>window.x=2</script>ok"), "Lumen\nok")
        self.assertEqual(self.text(b"<script>document.write(typeof x)</script>"), "Lumen\nundefined")

    def test_window(self):
        path = Path(self.enterContext(TemporaryDirectory()))/"legacy.img"
        format_volume(path, blocks=96)
        with Volume(path) as fs, Renderer() as device:
            fs.mkdir("sites")
            wallet = Wallet.attach(fs, "sites", DIRECTORY | Right.ADMIN)
            wallet.write("sky.html", APP)
            loader = Loader(wallet, servo=self.app)
            window = loader.load(loader.direct("oxbow:sky.html"), 480)
            try:
                self.assertEqual(window.page.title, "Asterism")
                self.assertFalse(window.children)
                host = FrameHost(window)
                self.assertEqual(host.pick(480, 240, 32, 120)[1], "")
                scene = Scene(512, 264)
                host.paint(scene, Rect(16, 12, 480, 240))
                out = bytearray(512*264*4)
                device.draw(scene.finish(), out)
                self.assertEqual(out[(13*512+18)*4:(13*512+19)*4], b"\x08\x7e\x88\xff")
                self.assertNotEqual(out[:4], b"\x08\x7e\x88\xff")
            finally:
                window.close()
            broker = Broker(Authority())
            result = browse(wallet, broker, "oxbow:sky.html", servo=self.app)
            self.assertEqual(result["title"], "Asterism")
            self.assertTrue(result["untrusted"])
            self.assertFalse(result["links"])
            with self.assertRaises(Denied):
                browse(wallet, broker, "oxbow:sky.html", (1,), servo=self.app)
            self.assertEqual(wallet.read("sky.html"), APP)


class Wire(unittest.TestCase):
    def test_text(self):
        def packet(s, op=11):
            header = HEADER.pack(b"NVG1", 160, 80, 1, len(s), 255)
            return header+COMMAND.pack(op, 255, 0, 8192, 4096, 0, len(s), 0, 0, 0)+s

        page = Canvas(160, packet("é".encode()))
        self.assertEqual(page.text(), "é")
        page.close()
        self.assertEqual(page.text(), "")
        for p in (packet(b"\x1b"), packet(b"\x00"), packet(b"\xff"), packet(b"x", 14), packet(b"")):
            with self.assertRaises(Invalid):
                Canvas(160, p)
        with self.assertRaises(Invalid):
            Canvas(161, packet(b"text"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
