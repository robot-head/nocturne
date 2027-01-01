"""Compositor-owned artwork, labels and controls. Client paint stays inside the body."""
from datetime import datetime
import random

from glass_art import MOON, TEAL, circle, emblem, icon, star
from glass_manager import HEADER, SPACES, TOP, Rect
from glass_render import Path2D

INK = "0c131e"
BAR = "111b28"
BODY = "111925"
TEXT = "d8e3ee"
MUTED = "92a7ba"
FAINT = "667e94"
RULE = "293949"
VIOLET = "b9abfa"
WARM = "f4bb83"
RED = "ff9299"
GREEN = "91d9ae"


def label(scene, x, baseline, text, paint=TEXT, size=14, face=0, tracking=0):
    scene.label(x, baseline, text, paint, size=size, font=face, tracking=tracking)


def mono(scene, x, baseline, text, paint=TEXT, size=14):
    if text:
        label(scene, x, baseline, text, paint, size, 2)


def cell(size):
    # DejaVu Sans Mono has an advance of 1233 units on a 2048-unit em.
    return size*1233/2048


def inset(scene, r, fill, edge, radius, border=1):
    scene.rect(r.x, r.y, r.w, r.h, edge, radius)
    scene.rect(r.x+border, r.y+border, r.w-2*border, r.h-2*border, fill, max(0, radius-border))


def shadow(scene, r, radius):
    for delta, dy, shade in ((19, 15, "020a1616"), (13, 11, "02091724"),
                              (7, 6, "01061736"), (3, 4, "01071248")):
        scene.rect(r.x-delta, r.y-delta+dy, r.w+2*delta, r.h+2*delta, shade, radius+delta)


def wallpaper(scene):
    w, h = scene.width, scene.height

    def wave(t, gap):
        return (Path2D().move(-w*.12, h*(.48+.61*t)+gap)
                .cubic(.24*w, h*(1.13-.02*t)+gap, .48*w, h*(.98-.27*t)+gap,
                       .67*w, h*(.5+.18*t)+gap)
                .cubic(.82*w, h*(.1+.4*t)+gap, w*.95, h*(.02+.41*t)+gap,
                       w*1.12, h*(-.06+.53*t)+gap))

    for i in range(22):
        shift = 1-i/22
        scene.path(wave(0, -h*.38*shift).line(w*1.12, h*2).line(-w*.12, h*2).close(),
                   "0871900c")
    for i in range(40):
        t = i/39
        scene.path(wave(t, 0).line(w*1.12, h*2).line(-w*.12, h*2).close(),
                   "34e5dd19" if i < 4 else "03263826")
        scene.path(wave(t, 0), "62efec41" if i % 4 == 0 else "68dfde18", stroke=.85)
    for i in range(7):
        path = (Path2D().move(-20, h*(.12+i*.016))
                .cubic(.23*w, h*(.18+i*.025), .42*w, h*(1.08+i*.01), 1.1*w, h*(.76+i*.05)))
        scene.path(path, "6b92c527", stroke=1)
    rng = random.Random(47)
    for _ in range(min(w//6, 220)):
        x, y = rng.random()*w, rng.random()**2*h*.7
        circle(scene, x, y, rng.uniform(.4, 1.2), rng.choice(("bcd8f170", "b0d8e443", "ebfff6b2")))
    for x, y, r in ((.07, .124, 5), (.53, .145, 3), (.904, .075, 4), (.72, .076, 2.6)):
        star(scene, w*x, h*y, r, "c9e8efc5")


def spaces(width):
    start = width//2-54
    return [Rect(start+36*i, 8, 33, 28) for i in range(SPACES)]


def shield(width):
    return Rect(width-(265 if width >= 800 else 157), 5, 87, 34)


def bar(scene, desk, apps, now=None):
    w = scene.width
    now = now or datetime.now().astimezone()
    current = desk.front
    dark = "0c1520"
    scene.rect(0, 0, w, TOP, dark)
    scene.rect(0, TOP-1, w, 1, "203343")
    emblem(scene, 15, 6, 31, dark)
    label(scene, 54, 28, "Nocturne", MOON, 16, 1, .2)
    if current and w >= 780:
        scene.rect(153, 14, 1, 16, "334450")
        label(scene, 173, 28, apps[current].label, MUTED, 14, 1)
    for i, box in enumerate(spaces(w)):
        active = desk.space == i
        if active:
            scene.rect(box.x, box.y, box.w, box.h, "1d3e48", 8)
        mono(scene, box.x+9, 26.5, f"0{i+1}", TEAL if active else MUTED, 12.5)
        if not active and any(s.space == i and not s.hidden for s in desk.windows.values()):
            circle(scene, box.x+16, 34, 1.4, TEAL)
    b = shield(w)
    color = TEAL if desk.seat.xray else MUTED
    if desk.seat.xray:
        scene.rect(b.x, b.y, b.w, b.h, "173b48", 8)
    icon(scene, "xray", b.x+6, 13, 18, color)
    label(scene, b.x+30, 27, "X-Ray", color, 13, 1)
    if w >= 800:
        scene.rect(w-171, 14, 1, 16, "334450")
        label(scene, w-154, 27, now.strftime("%a, %b %d"), TEXT, 13, 1)
    mono(scene, w-58, 27, now.strftime("%H:%M"), MOON, 13.5)


def controls(r):
    return ((name, Rect(r.x+r.w-dx, r.y+8, 29, 28)) for name, dx in (
        ("minimize", 105), ("maximize", 73), ("close", 41)))


def body(r):
    return Rect(r.x+2, r.y+HEADER, r.w-4, r.h-HEADER-2)


def window(scene, r, app, *, focus, xray, mouse, clock):
    accent = app.accent
    edge = accent if xray else ("526778" if focus else "304255")
    shadow(scene, r, 15)
    inset(scene, r, BODY, edge, 15, 2 if xray else 1)
    content = body(r)
    with scene.clip(r.x+2, r.y+2, r.w-4, r.h-4, 13):
        with scene.clip(content.x, content.y, content.w, content.h):
            app.paint(scene, content, focus and not xray, clock)
        if xray:
            scene.rect(content.x, content.y, content.w, content.h, "050c18be")
        scene.rect(r.x+1, r.y+1, r.w-2, HEADER-1, "1c2b3b" if focus else "182432")
        scene.rect(r.x+1, content.y-1, r.w-2, 1, "2c3c4e")
        icon(scene, app.icon, r.x+16, r.y+12, 20, accent, 1.8)
        with scene.clip(r.x+46, r.y+5, r.w-158, HEADER-10):
            label(scene, r.x+46, r.y+27.5, app.label, MOON, 14.5, 1)
            if app.note and r.w > 375:
                x = r.x+59+round(len(app.label)*8.7)
                label(scene, x, r.y+27, app.note, MUTED, 13)
        for name, b in controls(r):
            over = mouse and b.has(*mouse)
            if over:
                scene.rect(b.x, b.y, b.w, b.h, "87414e" if name == "close" else "314559", 6)
            icon(scene, name, b.x+6, b.y+5, 17, MOON if over else MUTED, 1.45)
        if xray:
            # Opaque compositor pixels back the trusted identity. Client
            # ink cannot leak through either the type or its background.
            scene.rect(content.x, content.y, content.w, 119, "0c1925")
            scene.rect(content.x, content.y+118, content.w, 1, "2a3b4a")
            x, y = r.x+22, r.y+HEADER+36
            icon(scene, "xray", x, y-19, 23, accent)
            label(scene, x+34, y, app.domain, accent, 17, 1)
            mono(scene, x, y+32, app.badge(), MOON, 13)
            label(scene, x, y+64, "Selection ready" if app.has_selection() else "No selection", MUTED, 14)


def dock_items(desk, apps):
    left = (desk.width-len(apps)*62)//2
    return [(key, Rect(left+62*i+5, desk.height-71, 52, 52)) for i, key in enumerate(apps)]


def dock(scene, desk, apps, mouse):
    items = dock_items(desk, apps)
    r = Rect(items[0][1].x-13, desk.height-78, 62*len(apps)+16, 66)
    shadow(scene, r, 20)
    inset(scene, r, "0f1928", "344c5b", 20)
    for key, b in items:
        app = apps[key]
        active = key == desk.front
        hover = mouse and b.has(*mouse)
        if active or hover:
            scene.rect(b.x, b.y, b.w, b.h, "263849" if hover else "1f3142", 14)
        icon(scene, app.icon, b.x+12, b.y+10, 28, app.accent, 2.1)
        if key in desk.windows:
            scene.rect(b.x+21, b.y+44, 10, 2.6, app.accent if active else FAINT, 1.3)
        if hover:
            w = len(app.label)*9+24
            x = b.x+(b.w-w)//2
            scene.rect(x, b.y-41, w, 28, BAR, 7)
            label(scene, x+12, b.y-22, app.label, MOON, 14, 1)


def hint(scene, message, *, trusted=False):
    if not message:
        return
    width = min(scene.width-24, len(message)*8+36)
    x = (scene.width-width)//2
    r = Rect(x, TOP+10, width, 36)
    inset(scene, r, "112432" if trusted else BAR, TEAL if trusted else "425065", 10)
    mono(scene, x+16, r.y+23, message[:(width-25)//8], MOON, 13)


def review(scene, action):
    """Return true only if every character of the request fits on screen."""
    w = min(790, scene.width-64)
    columns = int((w-64)/cell(14))
    def rows(text):
        return [text[i:i+columns] for i in range(0, len(text), columns)]
    origin, target = rows(action.source), rows(action.destination)
    height = 188+(len(origin)+len(target))*21
    visible = height <= scene.height-72
    x = (scene.width-w)//2
    y = (scene.height-(height if visible else 173))//2
    scene.rect(0, 0, scene.width, scene.height, "030b17cd")
    panel = Rect(x, y, w, height if visible else 173)
    inset(scene, panel, "102333", TEAL, 16, 2)
    icon(scene, "xray", x+25, y+23, 25, TEAL, 1.8)
    label(scene, x+63, y+43, "Open a link on another origin?", MOON, 21, 1)
    if not visible:
        label(scene, x+30, y+90, "The complete address does not fit. Approval is disabled.", WARM, 15)
        mono(scene, x+30, y+139, "Esc   Decline", TEXT)
        return False
    top = y+78
    for name, lines in (("Requested by", origin), ("Destination", target)):
        label(scene, x+32, top, name, MUTED, 13, 1)
        for line in lines:
            top += 21
            mono(scene, x+32, top, line, TEXT)
        top += 31
    scene.rect(x+28, top-9, w-56, 1, "354959")
    mono(scene, x+32, top+22, "Ctrl+Enter   Open once", TEAL, 14)
    mono(scene, x+w-152, top+22, "Esc   Decline", MUTED, 14)
    return True
