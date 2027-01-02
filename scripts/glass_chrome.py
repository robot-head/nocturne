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


def palette_button(width):
    return Rect(width - (386 if width >= 980 else 280), 7, 108, 30)


def tray_button(width):
    return Rect(width - (524 if width >= 1120 else 396), 7, 128, 30)


def bar(scene, desk, apps, now=None, *, tray=None, frame_ms=None):
    w = scene.width
    now = now or datetime.now().astimezone()
    current = desk.front
    dark = "0c1520"
    scene.rect(0, 0, w, TOP, dark)
    scene.rect(0, TOP-1, w, 1, "203343")
    emblem(scene, 15, 6, 31, dark)
    label(scene, 54, 28, "Nocturne", MOON, 16, 1, .2)
    if current and w >= 780:
        from glass_constellation import domain_halo
        scene.rect(153, 14, 1, 16, "334450")
        circle(scene, 166, 22, 3.5, domain_halo(apps[current]))
        label(scene, 177, 28, apps[current].label, MUTED, 14, 1)
    for i, box in enumerate(spaces(w)):
        active = desk.space == i
        if active:
            scene.rect(box.x, box.y, box.w, box.h, "1d3e48", 8)
        mono(scene, box.x+9, 26.5, f"0{i+1}", TEAL if active else MUTED, 12.5)
        if not active and any(s.space == i and not s.hidden for s in desk.windows.values()):
            circle(scene, box.x+16, 34, 1.4, TEAL)
    # Semisolate Feedforward Tray pill (when tray has staged items or wide bar)
    pending = tray.pending if tray is not None else []
    if w >= 1120 and (pending or tray is not None):
        tb = tray_button(w)
        glow = bool(pending)
        inset(scene, tb, "242b1d" if glow else "101b27", WARM if glow else "263949", 8)
        icon(scene, "pill", tb.x+7, tb.y+7, 16, WARM if glow else MUTED, 1.5)
        text = f"{len(pending)} Staged" if glow else "Semisolate"
        mono(scene, tb.x+28, tb.y+19, text, WARM if glow else MUTED, 11.5)
    # Super+K / Ctrl+K Omni-Palette trigger
    if w >= 980:
        pb = palette_button(w)
        inset(scene, pb, "101d2b", "2a4052", 8)
        icon(scene, "palette", pb.x+7, pb.y+7, 16, TEAL, 1.5)
        mono(scene, pb.x+28, pb.y+19, "Ctrl+K", MUTED, 11.5)
    # 120 Hz frame-time sparkline (when wide enough)
    if w >= 1280 and frame_ms:
        sx = spaces(w)[-1].x + 50
        samples = frame_ms[-12:]
        for idx, ms in enumerate(samples):
            bh = max(3, min(18, round(ms * 2.2)))
            clr = TEAL if ms <= 8.33 else WARM
            scene.rect(sx + idx * 5, 31 - bh, 3, bh, clr, 1)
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
    from glass_constellation import domain_halo, domain_tag
    halo = domain_halo(app)
    accent = app.accent
    edge = halo if xray else ("526778" if focus else "304255")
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
        icon(scene, app.icon, r.x+16, r.y+12, 20, halo if xray else accent, 1.8)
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
            scene.rect(content.x, content.y+118, content.w, 1, halo)
            x, y = r.x+22, r.y+HEADER+36
            icon(scene, "xray", x, y-19, 23, halo)
            label(scene, x+34, y, f"{app.domain}  ·  {domain_tag(app)}", halo, 16, 1)
            mono(scene, x, y+32, app.badge(), MOON, 13)
            label(scene, x, y+64, "Selection ready" if app.has_selection() else "No selection", MUTED, 14)


def omni_palette(scene, palette):
    if not palette.open:
        return
    w = min(620, scene.width - 64)
    matches = palette.matches()[:8]
    h = 74 + max(1, len(matches)) * 42
    x = (scene.width - w) // 2
    y = max(TOP + 24, (scene.height - h) // 3)
    scene.rect(0, 0, scene.width, scene.height, "040a1499")
    inset(scene, Rect(x, y, w, h), "0e1926", TEAL, 14, 2)
    icon(scene, "palette", x + 18, y + 18, 20, TEAL, 1.6)
    prompt = palette.query if palette.query else "Type an app, lens, or Constellation action…"
    mono(scene, x + 48, y + 33, prompt[:60], MOON if palette.query else FAINT, 14)
    scene.rect(x + 14, y + 52, w - 28, 1, RULE)
    if not matches:
        label(scene, x + 20, y + 84, "No matching Constellation command", MUTED, 13)
        return
    for i, item in enumerate(matches):
        ry = y + 60 + i * 42
        sel = i == palette.selected
        if sel:
            scene.rect(x + 10, ry, w - 20, 36, "1b3546", 8)
        label(scene, x + 22, ry + 16, item.title, MOON if sel else TEXT, 13, 1)
        mono(scene, x + 22, ry + 31, item.subtitle[:58], MUTED, 11)
        mono(scene, x + w - len(item.category) * 7 - 22, ry + 21, item.category, TEAL if sel else FAINT, 11)


def feedforward_panel(scene, pill, *, xray):
    if pill is None:
        return
    w = min(680, scene.width - 64)
    h = 204
    x = (scene.width - w) // 2
    y = TOP + 56
    inset(scene, Rect(x, y, w, h), "101f2d", WARM if not xray else TEAL, 14, 2)
    icon(scene, "pill", x + 20, y + 20, 22, WARM if not xray else TEAL, 1.7)
    label(scene, x + 52, y + 36, pill.task_label, MOON, 16, 1)
    mono(scene, x + 20, y + 64, f"Source: {pill.source_app}   Epoch: {pill.semisolate_epoch}   Files: {pill.changed_files_count}", MUTED, 12)
    mono(scene, x + 20, y + 86, f"Caps: {', '.join(pill.required_caps)}   Digest: {pill.digest[:14]}", TEAL, 12)
    mono(scene, x + 20, y + 112, pill.diff_summary[:76], TEXT, 12)
    scene.rect(x + 20, y + 144, w - 40, 1, RULE)
    if xray:
        mono(scene, x + 20, y + 174, "Ctrl+Enter   Commit Semisolate", TEAL, 13)
    else:
        mono(scene, x + 20, y + 174, "F12 then Ctrl+Enter   Commit", WARM, 13)
    mono(scene, x + w - 162, y + 174, "Esc   Rewind", MUTED, 13)


def overview_grid(scene, desk, apps):
    """Meridian spatial overview zoom showing all open windows as cards."""
    visible = desk.visible()
    scene.rect(0, TOP, scene.width, scene.height - TOP, "060e18d8")
    label(scene, 28, TOP + 34, f"Constellation 0{desk.space + 1} · Spatial Overview ({len(visible)} windows)", MOON, 16, 1)
    if not visible:
        label(scene, 28, TOP + 70, "No active windows in this Constellation", MUTED, 13)
        return
    cols = min(3, max(1, len(visible)))
    card_w = min(420, (scene.width - 56 - (cols - 1) * 18) // cols)
    card_h = 160
    for i, owner in enumerate(visible):
        app = apps[owner]
        col, row = i % cols, i // cols
        cx = 28 + col * (card_w + 18)
        cy = TOP + 56 + row * (card_h + 18)
        from glass_constellation import domain_halo, domain_tag
        halo = domain_halo(app)
        inset(scene, Rect(cx, cy, card_w, card_h), "101d2b", halo if owner == desk.front else RULE, 12, 2 if owner == desk.front else 1)
        icon(scene, app.icon, cx + 16, cy + 16, 22, halo, 1.8)
        label(scene, cx + 48, cy + 32, app.label, MOON, 15, 1)
        mono(scene, cx + 16, cy + 66, app.domain, halo, 12)
        mono(scene, cx + 16, cy + 92, domain_tag(app), MUTED, 12)
        mono(scene, cx + 16, cy + 124, app.note[:42], TEXT, 11.5)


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
