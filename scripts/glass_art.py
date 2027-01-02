"""Scalable Vello artwork shared by the trusted chrome and workspace apps."""
import math

from glass_render import Path2D

MOON = "eaf0f6"
TEAL = "40d7dc"
STRATA = "00768b"


def segment(scene, points, paint, weight):
    line = Path2D().move(*points[0])
    for point in points[1:]:
        line.line(*point)
    scene.path(line, paint, stroke=weight)


def arc(cx, cy, radius, start, end, *, extend=None):
    pieces = math.ceil(abs(end-start)/(math.pi/2))
    step = (end-start)/pieces
    bend = 4/3*math.tan(step/4)
    point = cx+radius*math.cos(start), cy+radius*math.sin(start)
    path = Path2D().move(*point) if extend is None else extend.line(*point)
    for i in range(pieces):
        a, b = start+i*step, start+(i+1)*step
        x, y = math.cos(a)*radius, math.sin(a)*radius
        u, v = math.cos(b)*radius, math.sin(b)*radius
        path.cubic(cx+x-bend*y, cy+y+bend*x, cx+u+bend*v, cy+v-bend*u, cx+u, cy+v)
    return path


def circle(scene, x, y, radius, paint, *, stroke=None):
    scene.path(arc(x, y, radius, 0, math.tau).close(), paint, stroke=stroke)


def star(scene, x, y, radius, paint):
    r, b = radius, radius*0.21
    scene.path(Path2D().move(x, y-r).cubic(x+b, y-b, x+b, y-b, x+r, y)
               .cubic(x+b, y+b, x+b, y+b, x, y+r).cubic(x-b, y+b, x-b, y+b, x-r, y)
               .cubic(x-b, y-b, x-b, y-b, x, y-r).close(), paint)


def emblem(scene, x, y, size, background="111821"):
    """The manuscript's 128-unit mark, recorded directly as vector commands."""
    s = size/128
    cx, cy = x+size/2, y+size/2
    for radius, paint in ((58, TEAL), (53.35, MOON)):
        for i in range(8):
            a = i*math.pi/4
            start, end = a+2.25/radius, a+math.pi/4-2.25/radius
            half = max(0.28, 0.66*s)
            path = arc(cx, cy, radius*s+half, start, end)
            arc(cx, cy, radius*s-half, end, start, extend=path)
            scene.path(path.close(), paint)
    thick = max(0.56, 1.3*s)
    for sign in (-1, 1):
        for side in (-1, 1):
            tick = side*2.9*s-thick/2
            start = sign*57.05*s-1.45*s
            scene.rect(cx+tick, cy+start, thick, 2.9*s, TEAL)
            scene.rect(cx+start, cy+tick, 2.9*s, thick, TEAL)
    for offset, radius, paint in ((0, 40, STRATA), (5, 35, MOON), (9.5, 30.5, background)):
        circle(scene, cx+offset*s, cy, radius*s, paint)
    for offset, length, paint in ((12.3, 56, STRATA), (17.6, 55, TEAL), (22.9, 52.5, STRATA)):
        segment(scene, [(cx-length*s, cy+offset*s), (cx+length*s, cy+offset*s)],
                paint, max(0.45, 1.3*s))
    star(scene, cx+9.7*s, cy, 20.9*s, TEAL)
    star(scene, cx+9.7*s, cy, 8.2*s, MOON)


def icon(scene, name, x, y, size, paint=MOON, weight=None):
    s = size/24
    weight = weight or max(1.1, s*1.75)

    def line(*points):
        segment(scene, [(x+s*a, y+s*b) for a, b in points], paint, weight)

    def ring(a, b, radius):
        circle(scene, x+s*a, y+s*b, radius*s, paint, stroke=weight)

    if name == "terminal":
        line((3, 5), (10, 12), (3, 19))
        line((12, 19), (21, 19))
    elif name == "editor":
        line((4, 20), (5.5, 14.5), (17.4, 2.6), (21.4, 6.6), (9.5, 18.5), (4, 20))
        line((14.8, 5.4), (18.6, 9.2))
        line((14, 20), (22, 20))
    elif name == "lumen":
        ring(12, 12, 10)
        line((7, 17), (10, 10), (17, 7), (14, 14), (7, 17))
        line((10, 10), (14, 14))
    elif name == "xray":
        line((12, 2), (21, 5), (20, 14), (17, 19), (12, 22),
             (7, 19), (4, 14), (3, 5), (12, 2))
        line((8, 12), (11, 15), (16, 9))
    elif name == "layers":
        line((2, 8), (12, 3), (22, 8), (12, 13), (2, 8))
        for offset in (12, 16):
            line((2, offset), (12, offset+5), (22, offset))
    elif name == "copy":
        line((9, 7), (20, 7), (20, 21), (9, 21), (9, 7))
        line((5, 17), (4, 17), (4, 3), (15, 3), (15, 4))
    elif name == "close":
        line((5, 5), (19, 19))
        line((5, 19), (19, 5))
    elif name == "minimize":
        line((4, 16), (20, 16))
    elif name == "maximize":
        line((5, 5), (19, 5), (19, 19), (5, 19), (5, 5))
    elif name == "check":
        line((3, 12), (9, 18), (21, 6))
    elif name == "search":
        ring(10, 10, 7)
        line((15, 15), (21, 21))
    elif name == "back":
        line((10, 5), (3, 12), (10, 19))
        line((3, 12), (21, 12))
    elif name == "forward":
        line((14, 5), (21, 12), (14, 19))
        line((3, 12), (21, 12))
    elif name == "reload":
        scene.path(arc(x+12*s, y+12*s, 8.5*s, -0.3, math.tau-0.98), paint, stroke=weight)
        line((17, 2), (17, 7), (12, 7))
    elif name == "lock":
        scene.rect(x+5*s, y+10*s, 14*s, 11*s, paint, radius=2*s)
        scene.path(arc(x+12*s, y+9*s, 5*s, math.pi, math.tau), paint, stroke=weight)
        line((7, 9), (7, 12))
        line((17, 9), (17, 12))
    elif name == "menu":
        for offset in (6, 12, 18):
            line((4, offset), (20, offset))
    elif name == "play":
        line((6, 4), (20, 12), (6, 20), (6, 4))
    elif name == "cartograph":
        line((3, 4), (21, 4), (21, 20), (3, 20), (3, 4))
        line((9, 4), (9, 20))
        line((15, 4), (15, 20))
        line((5, 9), (7, 9))
        line((11, 13), (13, 13))
    elif name == "observatory":
        ring(12, 12, 9.5)
        line((5, 13), (9, 13), (11, 7), (14, 17), (16, 12), (19, 12))
    elif name == "keystone":
        ring(8.5, 12, 4.5)
        line((13, 12), (21, 12))
        line((18, 12), (18, 16))
        line((21, 12), (21, 15))
    elif name == "loupe":
        ring(10.5, 10.5, 6.8)
        line((15.5, 15.5), (21, 21))
        line((8, 10.5), (13, 10.5))
        line((10.5, 8), (10.5, 13))
    elif name == "palette":
        line((4, 7), (20, 7))
        line((4, 12), (16, 12))
        line((4, 17), (12, 17))
        ring(18, 16, 2.5)
    elif name == "pill":
        line((7, 7), (17, 7))
        line((7, 17), (17, 17))
        scene.path(arc(x+7*s, y+12*s, 5*s, math.pi/2, 3*math.pi/2), paint, stroke=weight)
        scene.path(arc(x+17*s, y+12*s, 5*s, -math.pi/2, math.pi/2), paint, stroke=weight)
    elif name == "tile":
        line((3, 4), (11, 4), (11, 20), (3, 20), (3, 4))
        line((14, 4), (21, 4), (21, 11), (14, 11), (14, 4))
        line((14, 14), (21, 14), (21, 20), (14, 20), (14, 14))
    else:
        raise ValueError("unknown window icon")
