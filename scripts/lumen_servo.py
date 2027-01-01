"""Legacy HTML compatibility surface. Only Vesper-checked display records cross."""
from dataclasses import dataclass
from struct import pack

from display_pipe import DISPLAY, broker, read
from glass_render import COMMAND, HEADER
from lumen_dom import Invalid
from rv64 import ROOT
from wasm_reactor import Reactor


@dataclass(frozen=True)
class Ink:
    op: int
    color: int
    x: float
    y: float
    a: float
    b: float
    label: str


def records(packet, width):
    try:
        accepted, height = read(DISPLAY, packet)
        if accepted != width:
            raise Invalid()
        _, _, _, length, _, background = HEADER.unpack_from(packet)
        start = HEADER.size+length*COMMAND.size
        paints = []
        for row in COMMAND.iter_unpack(packet[HEADER.size:start]):
            op, color, x, y, a, b, size, *_ = row
            label = packet[start:start+size].decode("utf-8")
            if any(ord(c) < 32 or 127 <= ord(c) <= 159 for c in label):
                raise Invalid()
            paints.append(Ink(op, color, x/256, y/256, a/256, b/256, label))
            start += size
        return height, background, tuple(paints)
    except ValueError:
        raise Invalid() from None


class Servo(Reactor):
    def __init__(self):
        broker()
        super().__init__((ROOT/"build/lumen-servo.wasm").read_bytes())

    def page(self, data, width):
        if (type(data) is not bytes or not 0 < len(data) <= 131072
                or type(width) is not int or not 1 <= width <= 4096):
            raise Invalid()
        try:
            response = self.dispatch(1, pack("<I", width)+data, 4)
        except ValueError:
            raise Invalid() from None
        return Canvas(width, response.data)


class Canvas:
    """A fixed, clipped canvas. Page ink cannot create links or subframes."""
    frames = fragments = ()

    def __init__(self, width, packet):
        self.height, self.background, self._rows = records(packet, width)
        self.title = next((row.label[:256] for row in self._rows if row.label), "Lumen")
        self.width = width

    def close(self):
        self._rows = ()

    def reflow(self, width):
        return 0

    def href(self, x, y):
        return ""

    def anchor_y(self, name):
        return 0

    def text(self):
        return "\n".join(row.label for row in self._rows if row.label)

    def paint(self, scene, view, scroll=0):
        if type(scroll) is not int or scroll < 0:
            raise Invalid()
        with scene.clip(view.x, view.y, view.w, view.h):
            scene.rect(view.x, view.y, view.w, view.h, self.background)
            with scene.clip(view.x, view.y-scroll, self.width, self.height):
                for row in self._rows:
                    x, y = view.x+row.x, view.y+row.y-scroll
                    if row.op == 1:
                        scene.rect(x, y, row.a, row.b, row.color)
                    else:
                        scene.label(x, y, row.label, row.color, size=row.a, font=row.op-11)
