"""GlassTerm view of a sealed, normalized TIL1 data frame."""
from dataclasses import dataclass

from conduit import DataLane, PATHS
from conduit_plot import BINS, Extent, draw
from glass_art import MOON, TEAL, circle, segment
from glass_chrome import FAINT, MUTED, RULE, WARM, cell, label, mono
from glass_manager import Rect
from glass_render import Path2D


@dataclass(frozen=True)
class Chart:
    column: int
    extent: Extent
    marks: tuple


def render(column, values):
    """Run on the table worker. Return only bounded path records to the UI."""
    with DataLane(1) as lane:
        extent = draw(lane, values)
        with lane.receive() as frame:
            if frame.descriptor.kind != PATHS or not 1 <= frame.descriptor.rows <= 2*BINS-1:
                raise ValueError("unexpected plot frame")
            return Chart(column, extent, tuple(frame.paths()))


@dataclass(frozen=True)
class Area:
    box: Rect
    field: Rect
    extent: Extent

    def back(self, x, y):
        return self.box.has(x, y) and y < self.box.y+35 and x >= self.box.x+self.box.w-100

    def pick(self, x, y):
        if not self.field.has(x, y):
            return None
        # The abscissa of a dense bin denotes its final observation.
        k = self.extent.bins
        position = ((x-self.field.x)*65535/self.field.w-1024)/63487
        i = min(k-1, max(0, round(position*(k-1))))
        return (i+1)*self.extent.count//k-1


def _paint(r, g, b, a):
    # Conduit stores premultiplied channels. Vello accepts straight RGBA.
    if not a:
        return 0

    def channel(c):
        return (c*255+a//2)//a

    return channel(r) << 24 | channel(g) << 16 | channel(b) << 8 | a


def _ellipse(x, y, w, h):
    cx, cy = x+w/2, y+h/2
    dx, dy = 0.276142375*w, 0.276142375*h
    return (Path2D().move(cx, y)
            .cubic(cx+dx, y, x+w, cy-dy, x+w, cy)
            .cubic(x+w, cy+dy, cx+dx, y+h, cx, y+h)
            .cubic(cx-dx, y+h, x, cy+dy, x, cy)
            .cubic(x, cy-dy, cx-dx, y, cx, y).close())


def _marks(scene, field, marks):
    # The data plane can describe only these three inert shapes. In
    # particular, no supplied value can set the clip or install an action.
    with scene.clip(field.x, field.y, field.w, field.h):
        for op, r, g, b, a, x0, y0, x1, y1 in marks:
            paint = _paint(r, g, b, a)
            left, top = field.x+field.w*x0/65535, field.y+field.h*y0/65535
            right, bottom = field.x+field.w*x1/65535, field.y+field.h*y1/65535
            if op == 1:
                segment(scene, ((left, top), (right, bottom)), paint, 2)
            elif op == 2:
                scene.rect(min(left, right), min(top, bottom),
                           max(1, abs(right-left)), max(1, abs(bottom-top)), paint)
            elif op == 3:
                scene.path(_ellipse(min(left, right), min(top, bottom),
                                    max(1, abs(right-left)), max(1, abs(bottom-top))), paint)
            else:
                raise ValueError("unsupported path operation")


def _at(part, span):
    return (1024+(63487*part//span if span else 31743))/65535


def paint(scene, box, table, row, active, *, band=None, embedded=False):
    chart = table.chart
    e = chart.extent
    x, y, w, h = box.x, box.y, box.w, box.h
    value = table.value(row, chart.column)
    if w < 210 or h < 155:
        label(scene, x+max(4, w-86), y+22, "Esc   Table", TEAL, 12)
        if w >= 164 and h >= 63:
            mono(scene, x+12, y+50, str(value), MOON, 12)
        return Area(box, Rect(x, y, 0, 0), e)
    name = table.layout.names[chart.column]
    dense = e.bins < e.count
    segment(scene, [(x+15, y+22), (x+21, y+15), (x+26, y+19), (x+34, y+10)], TEAL, 2)
    limit = max(4, int((w-150)//cell(13)))
    title = name if len(name) <= limit else name[:limit-1]+"…"
    mono(scene, x+45, y+22, title, MOON, 13)
    after = x+58+len(title)*cell(13)
    if x+w-after > 240:
        label(scene, after, y+22, f"{e.count:,} row"+("s" if e.count != 1 else ""), MUTED, 12)
        if dense and x+w-after > 355:
            scene.rect(after+100, y+12, 6, 11, "0c6589", 1)
            label(scene, after+112, y+22, f"Range in {e.bins} bins", MUTED, 12)
    if not embedded:
        label(scene, x+w-86, y+22, "Esc   Table", TEAL, 12, 1)
    scene.rect(x, y+34, w, 1, RULE)

    gutter = min(w//3, max(53, 24+round(len(str(e.high))*cell(11))))
    field = Rect(x+gutter, y+50, w-gutter-18, h-114)
    span = e.high-e.low
    for i in (range(5) if field.h >= 125 else (0, 4)):
        yy = field.y+field.h*(1-_at(4-i, 4))
        scene.rect(field.x, yy, field.w, 1, RULE if i in (0, 4) else "1e2e3e")
    for endpoint in ((e.high, e.low) if span else (e.low,)):
        tick = str(endpoint)
        if len(tick)*cell(11) > gutter-17:
            tick = tick[:max(1, int((gutter-23)//cell(11)))]+"…"
        yy = field.y+field.h*(1-_at(endpoint-e.low, span))
        mono(scene, field.x-10-len(tick)*cell(11), yy+4, tick, MUTED, 11)
    mono(scene, field.x, field.y+field.h+17, "1", FAINT, 11)
    if e.count > 1:
        last = f"{e.count:,}"
        mono(scene, field.x+field.w-len(last)*cell(11), field.y+field.h+17, last, MUTED, 11)
    if field.w >= 240:
        label(scene, field.x+field.w/2-21, field.y+field.h+17, "Row", MUTED, 11)
    _marks(scene, field, chart.marks)
    if band:
        top = field.y+field.h*band.top/65535
        bottom = field.y+field.h*band.bottom/65535
        scene.rect(field.x, top, field.w, max(1, bottom-top), "40d7dc32")
        for edge in (top, bottom):
            scene.rect(field.x, edge, field.w, 1, TEAL)

    index = ((row+1)*e.bins-1)//e.count
    cursor = field.x+field.w*_at(index, e.bins-1)
    mark = field.y+field.h*(1-_at(value-e.low, span))
    with scene.clip(field.x-4, field.y-4, field.w+8, field.h+8):
        scene.rect(cursor-0.5, field.y, 1, field.h, "f4bb8380")
        circle(scene, cursor, mark, 5.5, "0c1520")
        circle(scene, cursor, mark, 3.5, WARM if active else MUTED)
    foot = y+h-35
    scene.rect(x, foot, w, 35, "121f2d")
    scene.rect(x, foot, w, 1, RULE)
    if band:
        text = f"{band.limits[0]} .. {band.limits[1]}" if band.limits else "Empty range"
        hint = "Ctrl+Enter   Prepare filter" if band.limits and table.command else "Esc   Clear"
        if embedded:
            hint = "Selected range"
        limit = (w-28)//7
        if len(text)+len(hint)+4 > limit:
            hint = ""
        mono(scene, x+14, foot+22, text if len(text) <= limit else text[:limit-1]+"…", TEAL, 11)
        mono(scene, x+w-16-len(hint)*cell(11), foot+22, hint, MOON, 11)
        return Area(box, field, e)
    number = f"Row {row+1:,}" if w >= 305 else str(row+1)
    mono(scene, x+14, foot+22, number, WARM, 12)
    offset = x+31+len(number)*cell(12)
    mono(scene, offset, foot+22, str(value), MOON, 11 if w < 260 else 12)
    if w >= 525 and embedded:
        label(scene, x+w-158, foot+22, "Click to inspect a row", MUTED, 12)
    elif w >= 525 and table.command:
        label(scene, x+w-225, foot+22, "Drag vertically to filter values", TEAL, 12)
    elif w >= 525:
        mono(scene, x+w-170, foot+22, "←  →", TEAL, 13)
        label(scene, x+w-125, foot+22, "Inspect samples", MUTED, 12)
    return Area(box, field, e)
