"""Compositor-owned artwork, labels and controls. Client paint stays inside the body."""
from datetime import datetime
from functools import lru_cache
import random

import local_library
from glass_art import MOON, TEAL, circle, emblem, icon, star
from glass_manager import HEADER, LINUX, SPACES, TOP, Rect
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
    left, gap = (132, 24) if width >= 1100 else (38, 19)
    return [Rect(left+gap*i, 3, gap-2, TOP-6) for i in range(SPACES)]


def overview(width):
    return Rect(3, 0, 119 if width >= 1100 else 31, TOP)


def shield(width):
    return Rect(width-157, 2, 91, TOP-4)


def tray(width):
    w = 114 if width >= 760 else 80
    return Rect(shield(width).x-w-8, 3, w, TOP-6)


def palette(width):
    w = 224 if width >= 1400 else (130 if width >= 1100 else 83)
    return Rect(max(width//2-w//2, spaces(width)[-1].x+64), 3, w, TOP-6)


@lru_cache(maxsize=1)
def _domains():
    return local_library.load("vesperglass/constellation/chrome", "chrome", {"halo": ("u64",)},
                              ("vesperglass/constellation", "vesperglass", "vesperglass/seat"))


@lru_cache(maxsize=8, typed=True)
def origin(owner):
    if type(owner) is not int or not 0 < owner < 1 << 64:
        raise ValueError("invalid surface owner")
    rgba = _domains().call("halo", owner)
    if rgba & 255 != 255:
        raise ValueError("unregistered surface owner")
    return f"{rgba >> 8:06x}"


def bar(scene, desk, apps, now=None, *, staged=None):
    w = scene.width
    now = now or datetime.now().astimezone()
    current = desk.front
    dark = "0c1520"
    scene.rect(0, 0, w, TOP, dark)
    scene.rect(0, TOP-1, w, 1, "203343")
    emblem(scene, 8, 2, 24, dark)
    if w >= 1100:
        label(scene, 41, 19, "Nocturne", MOON, 14, 1, .2)
        scene.rect(120, 6, 1, 16, "334450")
    for i, box in enumerate(spaces(w)):
        active = desk.space == i
        if active:
            scene.rect(box.x, box.y, box.w, box.h, "1d3e48", 6)
        x = box.x+box.w/2
        mono(scene, x-3.7, 18.5, str(i+1), TEAL if active else MUTED, 12)
        if not active and any(s.space == i and not s.hidden for s in desk.windows.values()):
            circle(scene, x, 23, 1.25, TEAL)
    command = palette(w)
    scene.rect(command.x, 3, command.w, command.h, "182939", 7)
    icon(scene, "search", command.x+8, 7, 13, MUTED, 1.4)
    label(scene, command.x+28, 18, "Find" if w < 1400 else "Find an app or action", TEXT, 11.5)
    if w >= 1100:
        mono(scene, command.x+command.w-58, 18, "Super K", MUTED, 11)
    x = spaces(w)[-1].x+38
    if current:
        app = apps[current]
        left = command.x-x-10
        icon(scene, app.icon, x, 6, 16, origin(current), 1.5)
        if left >= 32+len(app.label)*8:
            label(scene, x+22, 18.5, app.label, MOON, 12.5, 1)
        x = command.x+command.w+16
        end = tray(w).x-6 if staged else shield(w).x-(125 if w >= 1300 else 8)
        if end-x > 100:
            size = min((end-x-20)//7, 60)
            badge = app.badge()
            if len(badge) > size:
                badge = badge[:size-1]+"…"
            scene.rect(x, 4, min(len(badge)*7+18, end-x), 20, "172a35", 9)
            mono(scene, x+8, 18, badge, origin(current), 11)
    b = shield(w)
    color = TEAL if desk.seat.xray else MUTED
    if desk.seat.xray:
        scene.rect(b.x, b.y, b.w, b.h, "173b48", 7)
    icon(scene, "xray", b.x+5, 6, 16, color)
    label(scene, b.x+25, 18.5, "F12  X-Ray", color, 12, 1)
    if staged:
        r = tray(w)
        scene.rect(r.x, r.y, r.w, r.h, "342f24", 7)
        circle(scene, r.x+11, 14, 3.5, WARM)
        text = f"Staged    {staged.count}" if w >= 760 else f"Draft  {staged.count}"
        mono(scene, r.x+21, 18, text, WARM, 11)
    elif w >= 1300:
        label(scene, b.x-98, 18.5, now.strftime("%a, %b %d"), TEXT, 12, 1)
    scene.rect(w-61, 6, 1, 16, "334450")
    mono(scene, w-50, 18.5, now.strftime("%H:%M"), MOON, 12.5)


def controls(r):
    return ((name, Rect(r.x+r.w-dx, r.y+8, 29, 28)) for name, dx in (
        ("minimize", 105), ("maximize", 73), ("close", 41)))


def body(r):
    return Rect(r.x+2, r.y+HEADER, r.w-4, r.h-HEADER-2)


def window(scene, r, app, *, owner, focus, xray, mouse, clock, tiled=False, child=None, media_held=False):
    accent = origin(owner) if xray else app.accent
    edge = accent if xray else ("526778" if focus else "304255")
    if not tiled:
        shadow(scene, r, 15)
    # A Linux surface retains its amber margin outside X-Ray too.
    trusted = "f4ac51" if owner == LINUX and not xray else None
    inset(scene, r, BODY, trusted or edge, 15, 2 if xray or trusted else 1)
    content = body(r)
    if child:
        _, slot = child
        content = Rect(content.x, content.y, content.w, slot.y-content.y)
    with scene.clip(r.x+2, r.y+2, r.w-4, r.h-4, 13):
        with scene.clip(content.x, content.y, content.w, content.h):
            if media_held:
                label(scene, content.x+18, content.y+45, "Focus this window to show media", MUTED, 13)
            else:
                app.paint(scene, content, focus and not xray, clock)
        if child:
            view, slot = child
            view.paint(scene, slot)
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
            detail = ("Selection ready" if app.has_selection() else "No selection")
            if hasattr(app, "offer_label"):
                detail = app.offer_label()
            with scene.clip(x, y+42, r.w-38, 30):
                label(scene, x, y+64, detail, MUTED, 14)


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
