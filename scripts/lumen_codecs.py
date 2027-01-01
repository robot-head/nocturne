"""Media guest operations with type-specific validation at the renderer boundary."""
from base64 import b64decode, b64encode
from dataclasses import dataclass
from struct import Struct

from lumen_dom import Invalid
from lumen_html import document
from lumen_media import reader
from display_pipe import broker, read, FRAME
from rv64 import ROOT
from wasm_plan import Refused, require
from wasm_reactor import MAX_INPUT, Reactor

TYPES = {"image/webp": 1, "video/av1": 2}
GLYPH = Struct("<IIiiii")


@dataclass(frozen=True)
class Glyph:
    index: int
    cluster: int
    dx: int
    dy: int
    x: int
    y: int


@dataclass(frozen=True)
class Raster:
    width: int
    height: int
    packet: bytes


def decode_run(payload, text, count=65536):
    require(type(payload) is bytes and type(text) is bytes and type(count) is int)
    require(0 < len(payload) <= GLYPH.size*16384 and 0 < len(text) <= 65536 and 0 < count <= 65536)
    stamp = reader().call("glyphs", payload, text, count)
    require(stamp)
    glyphs = tuple(Glyph(*row) for row in GLYPH.iter_unpack(payload))
    require(sum(g.dx for g in glyphs) == stamp & 0xffffffff)
    return glyphs


class Media(Reactor):
    def __init__(self):
        broker()
        reader()
        super().__init__((ROOT/"build/lumen-codecs.wasm").read_bytes())

    def image(self, mime, data):
        require(mime in TYPES)
        reply = self.dispatch(TYPES[mime], data)
        return Raster(*read(FRAME, reply.data), reply.data)

    def first_packet(self, page):
        require(28 <= len(page) <= 65307)
        data = self.dispatch(3, page).data
        require(0 < len(data) <= min(65025, len(page)-28))
        return data

    def shape(self, face, text, *, count=65536):
        require(type(face) is bytes and type(text) is str and 0 < len(text) <= 65536)
        run = text.encode("utf-8")
        require(0 < len(face) <= MAX_INPUT-len(run) and len(run) <= 65536)
        return decode_run(self.dispatch(4, face+run, len(face)).data, run, count)

    def _admit(self, media, data, budget):
        budget.check()
        require(budget.calls > 0 and budget.images >= 20)
        budget.calls -= 1
        frame = self.image(media, data)
        require(len(frame.packet) <= budget.images)
        budget.images -= len(frame.packet)
        budget.check()
        return frame

    def page(self, arena, data, mime, budget):
        if mime in TYPES:
            try:
                frame = self._admit(mime, data, budget)
            except Refused:
                raise Invalid() from None
            label = "WebP" if mime == "image/webp" else "AV1"
            title = f"{label} image · {frame.width} × {frame.height}"
            markup = (f'<title>{title}</title><body><img alt="{title}" '
                      f'style="display:block;width:{frame.width}px"></body>')
            doc = document(arena, markup.encode())
            try:
                slot, = (i for i, r in enumerate(doc.head.rows, 1) if r.tag == "img")
                return doc, {slot: frame}
            except BaseException:
                doc.close()
                raise

        doc = document(arena, data, mime)
        try:
            images = {}
            for i, row in enumerate(doc.head.rows, 1):
                if budget.calls == 0 or budget.images < 20:
                    break
                if row.tag != "img":
                    continue
                # Inline media cannot initiate a network request or read a file.
                head, comma, encoded = row.attr("src").partition(",")
                if not comma or head not in ("data:image/webp;base64", "data:video/av1;base64"):
                    continue
                try:
                    blob = b64decode(encoded, validate=True)
                    if b64encode(blob).decode("ascii") == encoded:
                        images[i] = self._admit(head[5:-7], blob, budget)
                except ValueError:
                    # Leave the fallback alt text intact.
                    continue
            return doc, images
        except BaseException:
            doc.close()
            raise
