"""Mimi's artwork: an original, procedurally drawn fluffy kitten rig.

Fur-covered parts (head, body, legs...) are painted once, then posed per frame.
Only used at development time by generate_art.py; the app ships rendered frames.
All coordinates are in a 512x512 design space with the ground at y=GROUND.
"""
from __future__ import annotations

import math
import os
import random
from functools import lru_cache

from PIL import Image, ImageChops, ImageFilter
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPolygonF, QRadialGradient)

SIZE = 512
S = 2  # supersampling
GROUND = 468
WHITE = (255, 255, 255)
SHADE = (222, 208, 230)
MAUVE = (150, 122, 160)
PINK = QColor(255, 158, 184)
COLLAR = ((244, 126, 164), (255, 172, 198), (255, 186, 208), (246, 128, 168), (222, 98, 142))
IRIS = ((48, 62, 122), (82, 146, 222), (160, 232, 250))
FRIEND = os.environ.get("MIMI_FRIEND") == "1"  # Mochi, the ginger kitten
CREAM = ("chest", "paw")
if FRIEND:
    GINGER, GINGER_SHADE = (255, 211, 160), (233, 164, 104)
    COLLAR = ((92, 186, 176), (150, 222, 212), (168, 230, 220), (96, 190, 180), (58, 146, 138))
    IRIS = ((58, 92, 52), (124, 184, 92), (214, 240, 150))
ANCHORS = None  # when a dict, poses record where the head and neck are


def mix(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


def qc(c, a=255):
    return QColor(int(c[0]), int(c[1]), int(c[2]), int(a))


def to_pil(img: QImage) -> Image.Image:
    img = img.convertToFormat(QImage.Format_RGBA8888)
    return Image.frombytes("RGBA", (img.width(), img.height()), bytes(img.constBits()),
                           "raw", "RGBA", img.bytesPerLine())


def to_qt(im: Image.Image) -> QImage:
    data = im.convert("RGBA").tobytes()
    return QImage(data, im.width, im.height, im.width * 4, QImage.Format_RGBA8888).copy()


def new_image(w, h):
    img = QImage(int(w * S), int(h * S), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    return img


def hq(p: QPainter):
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    return p


def tuft(p, x, y, dx, dy, length, width, color, bend=0.0):
    """One tapered lock of fur."""
    nx, ny = -dy, dx
    tip = QPointF(x + dx * length + nx * bend * length, y + dy * length + ny * bend * length)
    path = QPainterPath(QPointF(x + nx * width / 2, y + ny * width / 2))
    path.quadTo(QPointF(x + nx * width * .55 + dx * length * .55, y + ny * width * .55 + dy * length * .55), tip)
    path.quadTo(QPointF(x - nx * width * .45 + dx * length * .5, y - ny * width * .45 + dy * length * .5),
                QPointF(x - nx * width / 2, y - ny * width / 2))
    p.fillPath(path, color)


def fur_part(pts, seed, edge=9.0, edge_fn=None, flow=(0, 1), radial=.5, density=1.0,
             hair=9.0, shade=1.0, halo=.55, pad=34, fade_top=0.0):
    """Paint a fluffy shape from an outline; returns (image, origin offset)."""
    rnd = random.Random(seed)
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    img = new_image(x1 - x0 + 2 * pad, y1 - y0 + 2 * pad)
    p = hq(QPainter(img))
    p.scale(S, S)
    p.translate(pad - x0, pad - y0)

    def tone(x, y):
        nx, ny = (x - cx) / rx, (y - cy) / ry
        d = nx * .28 + ny * .62
        rim = max(0, math.hypot(nx, ny) - .62) * .55
        return mix(WHITE, SHADE, max(0, d * .75 + rim) * shade)

    def direction(x, y, n=None):
        nx, ny = (x - cx) / rx, (y - cy) / ry
        dx = flow[0] * (1 - radial) + nx * radial
        dy = flow[1] * (1 - radial) + ny * radial
        if n:
            dx, dy = dx * .75 + n[0] * .6, dy * .75 + n[1] * .6
            k = dx * n[0] + dy * n[1]
            if k < .25:
                dx, dy = dx + n[0] * (.35 - k), dy + n[1] * (.35 - k)
        m = math.hypot(dx, dy) or 1
        return dx / m, dy / m

    poly = QPolygonF([QPointF(*q) for q in pts])
    shape = QPainterPath()
    shape.addPolygon(poly)
    shape.closeSubpath()

    # fluffy silhouette, two layers of locks
    n = len(pts)
    lengths = [math.dist(pts[i], pts[(i + 1) % n]) for i in range(n)]
    total = sum(lengths)
    for layer, (step, wid, k) in enumerate(((5.0, 11, 1.0), (3.2, 6, .8))):
        d, i, acc = 0.0, 0, 0.0
        while d < total:
            while acc + lengths[i] < d:
                acc += lengths[i]
                i += 1
            t = (d - acc) / (lengths[i] or 1)
            a, b = pts[i], pts[(i + 1) % n]
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            ex, ey = b[0] - a[0], b[1] - a[1]
            m = math.hypot(ex, ey) or 1
            nrm = (ey / m, -ex / m)
            if nrm[0] * (x - cx) + nrm[1] * (y - cy) < 0:
                nrm = (-nrm[0], -nrm[1])
            dx, dy = direction(x, y, nrm)
            ang = math.degrees(math.atan2((y - cy) / ry, (x - cx) / rx))
            e = edge * (edge_fn(ang) if edge_fn else 1)
            clump = .55 + .75 * abs(math.sin(d / 13.0 + layer))
            col = mix(tone(x, y), WHITE, .25 * rnd.random())
            tuft(p, x - nrm[0] * 5, y - nrm[1] * 5, dx, dy, (e * clump * (.75 + .5 * rnd.random())) * k + 5,
                 wid, qc(col), rnd.uniform(-.18, .18))
            d += step
    g = QRadialGradient(QPointF(cx - rx * .25, cy - ry * .4), max(rx, ry) * 1.55)
    g.setColorAt(0, qc(WHITE))
    g.setColorAt(.5, qc(mix(WHITE, SHADE, .12 * shade)))
    g.setColorAt(1, qc(mix(WHITE, SHADE, .95 * shade)))
    p.fillPath(shape, g)

    # soft inner coat
    area = 4 * rx * ry
    for _ in range(int(area / 26 * density)):
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)
        if not shape.contains(QPointF(x, y)):
            continue
        dx, dy = direction(x, y)
        a = rnd.uniform(-.5, .5)
        dx, dy = dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)
        c = tone(x, y)
        c = mix(c, WHITE, rnd.random() * .9) if rnd.random() < .6 else mix(c, SHADE, rnd.random() * .4)
        tuft(p, x, y, dx, dy, hair * rnd.uniform(.6, 1.3), rnd.uniform(1.4, 3.0), qc(c, rnd.uniform(50, 130)),
             rnd.uniform(-.3, .3))
    if fade_top:
        p.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        f = QLinearGradient(0, y0 - 6, 0, y0 + (y1 - y0) * fade_top)
        f.setColorAt(0, QColor(0, 0, 0, 0))
        f.setColorAt(1, QColor(0, 0, 0, 255))
        p.fillRect(QRectF(x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), f)
    p.end()
    if halo:
        img = add_halo(img, halo)
    return img, (x0 - pad, y0 - pad)


def add_halo(img, strength, radius=3.2, dy=1.5):
    im = to_pil(img)
    a = im.getchannel("A").filter(ImageFilter.GaussianBlur(radius * S))
    a = ImageChops.offset(a, 0, int(dy * S)).point(lambda v: int(min(255, v * 1.25) * strength))
    base = Image.new("RGBA", im.size, MAUVE + (0,))
    base.putalpha(a)
    return to_qt(Image.alpha_composite(base, im))


def oval(cx, cy, rx, ry, n=96, fn=None):
    out = []
    for i in range(n):
        t = 2 * math.pi * i / n
        kx, ky = fn(t) if fn else (1, 1)
        out.append((cx + rx * math.cos(t) * kx, cy + ry * math.sin(t) * ky))
    return out


# ---------------------------------------------------------------- parts
@lru_cache(None)
def part(name):
    global WHITE, SHADE
    if not FRIEND:
        return _part(name)
    keep = WHITE, SHADE
    WHITE, SHADE = ((255, 250, 242), (240, 214, 188)) if name in CREAM else (GINGER, GINGER_SHADE)
    try:
        return _part(name)
    finally:
        WHITE, SHADE = keep


def _part(name):
    if name == "head":
        def edge(a):  # long cheek ruffs, neat crown
            side = min(abs(a - 28), abs(a - 152))
            return .55 + 1.5 * math.exp(-(side / 26) ** 2)
        shape = lambda t: (1 + .07 * math.sin(t), 1 - .05 * max(0, math.sin(t)))
        return fur_part(oval(0, 0, 112, 92, fn=shape), 1, edge=9, edge_fn=edge, flow=(0, .4), radial=.8, hair=9,
                        shade=.8)
    if name == "body":
        shape = lambda t: (1 + .20 * math.sin(t), 1)
        return fur_part(oval(0, 0, 74, 88, fn=shape), 2, edge=10, flow=(0, 1), radial=.35, hair=12, shade=1.05)
    if name == "chest":
        return fur_part(oval(0, 0, 44, 36, fn=lambda t: (1 - .3 * max(0, math.sin(t)), 1)), 3, edge=15,
                        flow=(0, 1), radial=.35, hair=14, shade=.45, halo=.22, fade_top=.4)
    if name == "haunch":
        return fur_part(oval(0, 0, 40, 46), 4, edge=7, radial=.4, shade=1.0, halo=.4)
    if name == "paw":
        return fur_part(oval(0, 0, 25, 17), 5, edge=4, radial=.7, hair=6, shade=.75, halo=.6)
    if name == "arm":  # hangs down from the origin
        return fur_part(oval(0, 26, 20, 44), 6, edge=6, radial=.3, hair=9, shade=.8, halo=.42, fade_top=.35)
    if name == "leg":
        return fur_part(oval(0, 26, 21, 42, fn=lambda t: (1 - .08 * math.sin(t), 1)), 7, edge=6, radial=.3,
                        hair=9, shade=.85, halo=.45, fade_top=.25)
    if name == "torso":  # side view
        shape = lambda t: (1, 1 + .06 * math.cos(t))
        return fur_part(oval(0, 0, 100, 60, fn=shape), 8, edge=12, flow=(-.35, 1), radial=.35, hair=12, shade=1.0)
    if name == "curl":
        return fur_part(oval(0, 0, 138, 74, fn=lambda t: (1, 1 - .12 * max(0, math.sin(t)))), 9, edge=11,
                        flow=(.4, .8), radial=.4, hair=13, shade=1.0)
    if name == "loaf":
        return fur_part(oval(0, 0, 118, 72, fn=lambda t: (1 + .06 * math.sin(t), 1 - .15 * max(0, math.sin(t)))),
                        10, edge=11, flow=(0, 1), radial=.4, hair=12, shade=1.0)
    if name == "ear":
        pts = bezier_loop([((-36, 28), (-34, -14), (-22, -52), (-6, -62)), ((-6, -62), (14, -50), (32, -10), (40, 26)),
                           ((40, 26), (18, 40), (-16, 40), (-36, 28))])
        img, o = fur_part(pts, 11, edge=5, flow=(0, -.3), radial=.7, hair=8, shade=.6, halo=.5)
        p = hq(QPainter(img))
        p.scale(S, S)
        p.translate(-o[0], -o[1])
        inner = QPainterPath(QPointF(-20, 24))
        inner.cubicTo(-20, -8, -13, -36, -5, -44)
        inner.cubicTo(8, -34, 20, -6, 25, 24)
        inner.closeSubpath()
        g = QLinearGradient(0, -44, 0, 30)
        g.setColorAt(0, QColor(255, 190, 208))
        g.setColorAt(.7, QColor(255, 158, 186))
        g.setColorAt(1, QColor(255, 200, 215))
        p.fillPath(inner, g)
        r = random.Random(5)
        for i in range(15):  # inner fluff
            x = -23 + i * 3.4
            tuft(p, x, 31, (x - 2) * -.006, -1, r.uniform(20, 38) * (1 - abs(x) / 48), 6, QColor(255, 250, 253, 225),
                 r.uniform(-.2, .2))
        p.end()
        return img, o
    raise KeyError(name)


def bezier_loop(segs, n=24):
    out = []
    for a, b, c, d in segs:
        for i in range(n):
            t = i / n
            u = 1 - t
            out.append(tuple(u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k] for k in (0, 1)))
    return out


def put(p, name, x, y, rot=0, sx=1.0, sy=1.0):
    if ANCHORS is not None:
        return
    img, o = part(name)
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    p.scale(sx, sy)
    p.drawImage(QRectF(o[0], o[1], img.width() / S, img.height() / S), img)
    p.restore()


def draw_tail(p, pts, r0=15, r1=21, seed=21):
    """Fluffy tail along a cubic bezier (4 control points); plume widest past the middle."""
    if ANCHORS is not None:
        return
    rnd = random.Random(seed)
    a, b, c, d = pts
    layer = new_image(SIZE, SIZE)
    q = hq(QPainter(layer))
    q.scale(S, S)
    N = 60
    for i in range(N + 1):
        t = i / N
        u = 1 - t
        x, y = (u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * d[k] for k in (0, 1))
        tx, ty = (3 * u * u * (b[k] - a[k]) + 6 * u * t * (c[k] - b[k]) + 3 * t * t * (d[k] - c[k]) for k in (0, 1))
        m = math.hypot(tx, ty) or 1
        tx, ty = tx / m, ty / m
        r = (r0 + (r1 - r0) * math.sin(min(1, t * 1.25) * math.pi / 2)) * (1 if t < .8 else math.sqrt(max(.05, 1 - ((t - .8) / .23) ** 2)))
        for side in (-1, 1, -.5, .5, 0):
            for _ in range(2):
                nx, ny = -ty * side, tx * side
                col = mix(GINGER if FRIEND else WHITE, GINGER_SHADE if FRIEND else SHADE, max(0, (nx * .3 + ny * .8)) * .9 + .05 + rnd.random() * .12)
                k = .45 * abs(side) + .1
                dx, dy = nx * k + tx * .8 + rnd.uniform(-.1, .1), ny * k + ty * .8 + rnd.uniform(-.1, .1)
                m2 = math.hypot(dx, dy) or 1
                tuft(q, x + nx * r * .55, y + ny * r * .55, dx / m2, dy / m2, r * rnd.uniform(.9, 1.35), r * .75, qc(col),
                     rnd.uniform(-.15, .15))
    q.end()
    p.drawImage(QRectF(0, 0, SIZE, SIZE), add_halo(layer, .5))


# ---------------------------------------------------------------- face
def draw_eye(p, x, y, open_=1.0, gaze=(0, 0), style="open", side=1, scale=1.0):
    p.save()
    p.translate(x, y)
    p.scale(scale, scale)
    ink = QColor(74, 56, 84)
    if style in ("closed", "happy") or open_ < .12:
        pen = QPen(ink, 4.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        k = -1 if style == "happy" else 1
        path = QPainterPath(QPointF(-20, -2 * k))
        path.quadTo(0, 19 * k, 20, -2 * k)
        p.translate(0, 5 if k > 0 else 8)
        p.drawPath(path)
        p.setPen(QPen(ink, 3, Qt.SolidLine, Qt.RoundCap))
        if k > 0:
            p.drawLine(QPointF(19 * side, 0), QPointF(25 * side, 4))
            p.drawLine(QPointF(14 * side, 4), QPointF(18 * side, 10))
        p.restore()
        return
    rx, ry = 23.5, 28 * open_
    clip = QPainterPath()
    clip.addEllipse(QPointF(0, 0), rx, ry)
    p.fillPath(clip, QColor(60, 44, 74))
    p.save()
    p.setClipPath(clip, Qt.IntersectClip)
    gx, gy = gaze[0] * 5, gaze[1] * 5
    g = QLinearGradient(0, -28, 0, 28)  # iris: dusk blue into bright aqua
    g.setColorAt(0, qc(IRIS[0]))
    g.setColorAt(.5, qc(IRIS[1]))
    g.setColorAt(1, qc(IRIS[2]))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(gx, gy + 1), 21.5, 25.5)
    p.setBrush(QColor(34, 26, 56))
    p.drawEllipse(QPointF(gx, gy - 1), 12.5, 16.5)
    glow = QRadialGradient(QPointF(gx, gy + 18), 16)
    glow.setColorAt(0, QColor(205, 248, 255, 200))
    glow.setColorAt(1, QColor(205, 248, 255, 0))
    p.setBrush(glow)
    p.drawEllipse(QPointF(gx, gy + 16), 17, 10)
    p.setBrush(QColor(255, 255, 255, 250))
    p.drawEllipse(QPointF(gx * .5 - 7, gy * .5 - 11), 8, 9)
    p.setBrush(QColor(255, 255, 255, 225))
    p.drawEllipse(QPointF(gx * .5 + 9, gy * .5 + 9), 4, 4.4)
    p.drawEllipse(QPointF(gx * .5 + 8, gy * .5 - 14), 2.2, 2.2)
    p.restore()
    lash = QPainterPath(QPointF(-rx - .5, -ry * .25))
    lash.cubicTo(-rx * .8, -ry * 1.28, rx * .8, -ry * 1.28, rx + .5, -ry * .25)
    p.setPen(QPen(ink, 4.2, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawPath(lash)
    p.setPen(QPen(ink, 3, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(side * rx, -ry * .3), QPointF(side * (rx + 6), -ry * .3 - 5))
    p.restore()


def draw_face(p, f):
    """Face features centred on the head origin. 'turn' slides features for a 3/4 look."""
    tx, ty = f.get("turn", 0) * 22, f.get("nod", 0) * 12
    near = 1 - .10 * abs(f.get("turn", 0))
    ls, rs = (near, 1) if f.get("turn", 0) < 0 else (1, near)
    blush = f.get("blush", .6)
    for x in (-68, 68):
        g = QRadialGradient(QPointF(x + tx * .8, 38 + ty), 27)
        g.setColorAt(0, QColor(255, 140, 172, int(170 * blush)))
        g.setColorAt(1, QColor(255, 150, 180, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(x + tx * .8, 38 + ty), 27, 19)
    o, st, gz = f.get("open", 1), f.get("eyes", "open"), f.get("gaze", (0, 0))
    wide = f.get("wide", 1.0) * 1.14
    draw_eye(p, -45 + tx, 10 + ty, o, gz, st, -1, ls * wide)
    draw_eye(p, 45 + tx, 10 + ty, o, gz, st, 1, rs * wide)
    mx, my = tx * 1.15, 36 + ty
    ink = QColor(120, 84, 112)
    mouth = f.get("mouth", 0)  # 0 closed .. 1 open
    p.setBrush(Qt.NoBrush)
    if mouth > .05:
        h = 6 + 17 * mouth
        m = QPainterPath(QPointF(mx - 13, my + 13))
        m.quadTo(mx, my + 18, mx + 13, my + 13)
        m.cubicTo(mx + 13, my + 13 + h, mx - 13, my + 13 + h, mx - 13, my + 13)
        p.fillPath(m, QColor(196, 84, 112))
        p.save()
        p.setClipPath(m, Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 150, 172))
        p.drawEllipse(QPointF(mx, my + 13 + h * .85), 10, h * .45)
        p.restore()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(ink, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    w = QPainterPath(QPointF(mx - 19, my + 11))
    w.cubicTo(mx - 15, my + 20, mx - 3, my + 19, mx, my + 8)
    w.cubicTo(mx + 3, my + 19, mx + 15, my + 20, mx + 19, my + 11)
    p.drawPath(w)
    if f.get("tongue"):
        t = f["tongue"]
        p.setPen(QPen(QColor(236, 116, 146), 1.4))
        p.setBrush(QColor(255, 158, 180))
        p.drawRoundedRect(QRectF(mx - 7, my + 15, 14, 6 + 13 * t), 7, 7)
    nose = QPainterPath(QPointF(mx - 8, my - 1))
    nose.cubicTo(mx - 7, my - 5.5, mx + 7, my - 5.5, mx + 8, my - 1)
    nose.cubicTo(mx + 7, my + 5, mx + 2, my + 8, mx, my + 8)
    nose.cubicTo(mx - 2, my + 8, mx - 7, my + 5, mx - 8, my - 1)
    g = QLinearGradient(0, my - 5, 0, my + 8)
    g.setColorAt(0, QColor(255, 172, 192))
    g.setColorAt(1, QColor(246, 122, 156))
    p.fillPath(nose, g)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 190))
    p.drawEllipse(QPointF(mx - 2.5, my - 1.4), 2.4, 1.4)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(160, 136, 172, 150), 1.7, Qt.SolidLine, Qt.RoundCap))
    droop = f.get("whisk", 0)
    for s in (-1, 1):
        for j, dy in enumerate((-5, 6, 17)):
            q = QPainterPath(QPointF(tx + s * 74, 32 + ty + dy * .6))
            q.quadTo(tx * .6 + s * 102, 26 + ty + dy * 1.1, tx * .4 + s * 131, 30 + ty + dy * 1.7 + droop * 5)
            p.drawPath(q)


def draw_head(p, x, y, f):
    p.save()
    p.translate(x, y)
    p.rotate(f.get("tilt", 0))
    s = f.get("scale", 1.0)
    p.scale(s, s)
    turn = f.get("turn", 0)
    if ANCHORS is not None:
        t = p.worldTransform()
        ANCHORS["head"] = [t.m11() / S, t.m12() / S, t.m21() / S, t.m22() / S, t.dx() / S, t.dy() / S, turn, f.get("nod", 0)]
        return p.restore()
    put(p, "ear", -66 + turn * 7, -70 + f.get("nod", 0) * -3, -20 + f.get("ear_l", 0))
    put(p, "ear", 66 + turn * 7, -70 + f.get("nod", 0) * -3, 20 - f.get("ear_r", 0), -1)
    put(p, "head", 0, 0)
    if FRIEND:  # tabby stripes and a pale muzzle
        g = QRadialGradient(QPointF(turn * 22, 52), 62)
        g.setColorAt(0, QColor(255, 250, 242, 245))
        g.setColorAt(.55, QColor(255, 250, 242, 200))
        g.setColorAt(1, QColor(255, 250, 242, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(turn * 22, 52), 62, 40)
        for x, l in ((-24, 26), (0, 36), (24, 26)):
            for j in range(5):
                tuft(p, x + turn * 12 + j - 2, -86 + j * 2, x * -.004, 1, l, 7, QColor(222, 142, 78, 120), .05)
    draw_face(p, f)
    # little forelock
    for i, (dx, l) in enumerate(((-.42, 17), (-.12, 25), (.2, 22), (.5, 15))):
        tuft(p, turn * 8 + (i - 1.5) * 6, -92, dx, 1, l, 9, qc(GINGER if FRIEND else WHITE, 235), .12)
    p.restore()


def draw_collar(p, x, y, w=54, swing=0.0, rot=0):
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    if ANCHORS is not None:
        t = p.worldTransform()
        ANCHORS["neck"] = [t.m11() / S, t.m12() / S, t.m21() / S, t.m22() / S, t.dx() / S, t.dy() / S]
        return p.restore()
    pen = QPen(qc(COLLAR[0]), 11, Qt.SolidLine, Qt.RoundCap)
    p.setBrush(Qt.NoBrush)
    path = QPainterPath(QPointF(-w, -8))
    path.quadTo(0, 21, w, -8)
    p.setPen(pen)
    p.drawPath(path)
    p.setPen(QPen(qc(COLLAR[1]), 5, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(path)
    for s in (-1, 1):  # bow
        b = QPainterPath(QPointF(0, 7))
        b.cubicTo(s * 10, -10, s * 32, -14, s * 33, -2)
        b.cubicTo(s * 36, 8, s * 34, 22, s * 27, 23)
        b.cubicTo(s * 18, 24, s * 8, 16, 0, 7)
        g = QLinearGradient(0, -12, 0, 24)
        g.setColorAt(0, qc(COLLAR[2]))
        g.setColorAt(1, qc(COLLAR[3]))
        p.setPen(QPen(qc(COLLAR[4]), 1.6))
        p.setBrush(g)
        p.drawPath(b)
        p.setPen(QPen(qc(COLLAR[4], 150), 1.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(s * 9, 7), QPointF(s * 20, 5))
    p.save()  # water-drop charm
    p.translate(0, 12)
    p.rotate(swing)
    d = QPainterPath(QPointF(0, 2))
    d.cubicTo(4, 11, 11, 15, 11, 23)
    d.cubicTo(11, 38, -11, 38, -11, 23)
    d.cubicTo(-11, 15, -4, 11, 0, 2)
    g = QLinearGradient(0, 2, 0, 34)
    g.setColorAt(0, QColor(196, 238, 255))
    g.setColorAt(1, QColor(84, 172, 240))
    p.setPen(QPen(QColor(62, 138, 210), 1.6))
    p.setBrush(g)
    p.drawPath(d)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, 220))
    p.drawEllipse(QPointF(-4, 21), 2.6, 4)
    p.restore()
    p.setPen(QPen(qc(COLLAR[4]), 1.6))
    p.setBrush(qc(COLLAR[1]))
    p.drawEllipse(QPointF(0, 6), 8, 7.5)
    p.restore()


def toes(p, x, y, rot=0):
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    p.setPen(QPen(QColor(178, 150, 186, 190), 2.2, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(-7, 4), QPointF(-7.5, 12))
    p.drawLine(QPointF(7, 4), QPointF(7.5, 12))
    p.restore()


def bean_paw(p, x, y, rot=0, s=1.0):
    """Raised paw showing its pink beans."""
    put(p, "paw", x, y, rot, s, s * 1.25)
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    p.scale(s, s)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 158, 184))
    p.drawEllipse(QPointF(0, 5), 8.5, 6.5)
    for bx, by in ((-11, -5), (-4, -10), (4, -10), (11, -5)):
        p.drawEllipse(QPointF(bx, by), 3.3, 3.8)
    p.restore()


# ---------------------------------------------------------------- props
def heart_path(x, y, s):
    h = QPainterPath(QPointF(x, y + s * .9))
    h.cubicTo(x - s * 1.5, y - s * .1, x - s * .75, y - s * 1.1, x, y - s * .35)
    h.cubicTo(x + s * .75, y - s * 1.1, x + s * 1.5, y - s * .1, x, y + s * .9)
    return h


def draw_bowl(p, x, y, ripple=0.0, front=False):
    if not front:
        p.setPen(QPen(QColor(220, 104, 146), 2))
        p.setBrush(QColor(255, 206, 222))
        p.drawEllipse(QPointF(x, y - 30), 60, 14)
        g = QLinearGradient(0, y - 40, 0, y - 18)
        g.setColorAt(0, QColor(122, 200, 246))
        g.setColorAt(1, QColor(190, 238, 255))
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(x, y - 28), 52, 10)
        p.setBrush(Qt.NoBrush)
        for k in (0, .5):
            r = (ripple + k) % 1
            p.setPen(QPen(QColor(255, 255, 255, int(220 * (1 - r))), 1.8))
            p.drawEllipse(QPointF(x, y - 28), 8 + 40 * r, 1.5 + 7.5 * r)
        return
    b = QPainterPath(QPointF(x - 60, y - 30))
    b.cubicTo(x - 56, y - 12, x + 56, y - 12, x + 60, y - 30)
    b.cubicTo(x + 60, y - 8, x + 50, y + 6, x + 36, y + 6)
    b.lineTo(x - 36, y + 6)
    b.cubicTo(x - 50, y + 6, x - 60, y - 8, x - 60, y - 30)
    g = QLinearGradient(x - 60, 0, x + 60, 0)
    g.setColorAt(0, QColor(255, 188, 210))
    g.setColorAt(.35, QColor(255, 214, 228))
    g.setColorAt(1, QColor(244, 138, 174))
    p.setPen(QPen(QColor(220, 104, 146), 2))
    p.setBrush(g)
    p.drawPath(b)
    p.fillPath(heart_path(x, y - 6, 8), QColor(255, 255, 255, 235))


def draw_drop(p, x, y, s, alpha=255):
    d = QPainterPath(QPointF(x, y - s * 1.3))
    d.cubicTo(x + s * .3, y - s * .6, x + s * .8, y - s * .2, x + s * .8, y + s * .3)
    d.cubicTo(x + s * .8, y + s * 1.2, x - s * .8, y + s * 1.2, x - s * .8, y + s * .3)
    d.cubicTo(x - s * .8, y - s * .2, x - s * .3, y - s * .6, x, y - s * 1.3)
    p.setPen(QPen(QColor(70, 150, 220, alpha), 1.4))
    p.setBrush(QColor(140, 212, 250, alpha))
    p.drawPath(d)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(255, 255, 255, int(alpha * .85)))
    p.drawEllipse(QPointF(x - s * .3, y + s * .3), s * .17, s * .27)


def draw_yarn(p, x, y, r, rot):
    p.save()
    p.translate(x, y)
    g = QRadialGradient(QPointF(-r * .3, -r * .4), r * 1.6)
    g.setColorAt(0, QColor(226, 208, 255))
    g.setColorAt(1, QColor(158, 126, 222))
    p.setPen(QPen(QColor(132, 102, 196), 2))
    p.setBrush(g)
    p.drawEllipse(QPointF(0, 0), r, r)
    p.rotate(rot)
    p.setBrush(Qt.NoBrush)
    clip = QPainterPath()
    clip.addEllipse(QPointF(0, 0), r - 1, r - 1)
    p.setClipPath(clip)
    for a, c in ((0, QColor(140, 110, 206)), (62, QColor(242, 232, 255)), (125, QColor(140, 110, 206))):
        p.rotate(a)
        p.setPen(QPen(c, 2))
        for k in (-.75, -.25, .25, .75):
            p.drawArc(QRectF(-r * 1.3, k * r - r * .5, r * 2.6, r), 20 * 16, 140 * 16)
    p.restore()


def draw_treat(p, x, y, s, bite=0.0, rot=0):
    """A fish-shaped biscuit; 'bite' eats it from the left."""
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    p.scale(s, s)
    p.setClipRect(QRectF(-34 + 70 * bite, -30, 80, 60))
    f = QPainterPath(QPointF(-28, 0))
    f.cubicTo(-16, -19, 8, -19, 17, -3)
    f.lineTo(33, -14)
    f.quadTo(28, 0, 33, 14)
    f.lineTo(17, 3)
    f.cubicTo(8, 19, -16, 19, -28, 0)
    g = QLinearGradient(0, -18, 0, 18)
    g.setColorAt(0, QColor(255, 218, 160))
    g.setColorAt(1, QColor(238, 164, 96))
    p.setPen(QPen(QColor(200, 122, 66), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(g)
    p.drawPath(f)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(140, 78, 44))
    p.drawEllipse(QPointF(-15, -3), 2.4, 2.8)
    p.setPen(QPen(QColor(200, 122, 66), 1.8, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(-10, -7, 9, 14), -80 * 16, 160 * 16)
    p.drawArc(QRectF(-1, -6, 8, 12), -80 * 16, 160 * 16)
    p.restore()


# ---------------------------------------------------------------- poses
def pose_sit(p, a):
    br = a.get("breath", 0)
    hx, hy = a.get("hx", 0), a.get("hy", 0)
    tw = a.get("tail", 0)
    lift = a.get("tail_up", 0)
    if not a.get("no_tail"):
        draw_tail(p, ((312, 428), (398, 452), (418 + tw * 14, 372 - lift * 60), (386 + tw * 34, 330 - lift * 110 + abs(tw) * 6)))
    put(p, "haunch", 192, 414, 12)
    put(p, "haunch", 320, 414, -12)
    put(p, "body", 256, 372 - br * 1.5, 0, 1 + br * .012, 1 + br * .018)
    put(p, "paw", 186, 455, 0, .95, .85)
    put(p, "paw", 326, 455, 0, .95, .85)
    for s, k in ((-1, "l"), (1, "r")):
        raise_ = a.get("paw_" + k, 0)
        if raise_ > .02:  # lifted arm with beans
            ang = -s * (20 + 105 * raise_)
            ox, oy = 256 + s * 44, 360 - br
            put(p, "arm", ox, oy, ang, .95, .95)
            th = math.radians(ang)
            L = 62
            bean_paw(p, ox - math.sin(th) * L, oy + math.cos(th) * L, ang + 180, .92)
        else:
            put(p, "arm", 256 + s * 30, 394 - br, 0)
            put(p, "paw", 256 + s * 31, 455)
            toes(p, 256 + s * 31, 455)
    put(p, "chest", 256 + hx * .2, 336 - br * 2)
    if a.get("front"):
        a["front"](p)
    draw_collar(p, 256 + hx * .35, 292 + hy * .5 - br * 1.5, swing=a.get("swing", 0))
    draw_head(p, 256 + hx, 206 + hy - br * 2.5, a["face"])


def pose_dangle(p, a):
    sw = a.get("sway", 0)
    p.save()
    p.translate(256, 80)
    p.rotate(sw * 4)
    p.translate(-256, -80)
    draw_tail(p, ((270, 420), (330, 450), (372 - sw * 22, 446), (364 - sw * 40, 398)))
    for s in (-1, 1):
        put(p, "leg", 256 + s * 36, 398, -s * 10 + sw * 9, 1, .9)
        put(p, "paw", 256 + s * 48 - sw * 9, 455, -s * 14 + sw * 8, .95, .95)
    put(p, "body", 256, 352, 0, .9, 1.02)
    put(p, "chest", 256, 326)
    for s in (-1, 1):
        put(p, "arm", 256 + s * 46, 316, -s * (26 + 5 * sw * s), .85, .82)
    draw_collar(p, 256, 282, swing=-sw * 16)
    draw_head(p, 256, 196, a["face"])
    p.restore()


def pose_side(p, a):
    """Facing right. Used by walking, stretching and drinking."""
    bx, by = a.get("bx", 226), a.get("by", 368)
    rot = a.get("rot", 0)
    tail = a.get("tail", 0)
    th = math.radians(rot)

    def at(x, y):
        return bx + x * math.cos(th) - y * math.sin(th), by + x * math.sin(th) + y * math.cos(th)
    legs = a["legs"]  # [(attach_x, swing_deg, length_scale)] far-front, far-back, near-front, near-back

    def leg(i, far):
        lx, sw, ln = legs[i]
        x, y = at(lx, 18)
        x += 9 if far else 0
        put(p, "leg", x, y, sw, .92, ln)
        t = math.radians(sw)
        L = 66 * ln
        px, py = x - math.sin(t) * L + 5, y + math.cos(t) * L
        put(p, "paw", px, py, sw * .35, .92, .88)
        if not far:
            toes(p, px + 6, py - 1)
    tx, ty = at(-84, -14)
    draw_tail(p, ((tx, ty), (tx - 48, ty - 6), (tx - 66 + tail * 16, ty - 78), (tx - 30 + tail * 34, ty - 118)))
    leg(0, True)
    leg(1, True)
    put(p, "torso", bx, by, rot, 1, 1 + a.get("breath", 0) * .015)
    leg(3, False)
    leg(2, False)
    hx, hy = a["head"]
    cx, cy = at(76, 4)
    put(p, "chest", cx, cy, rot * .5 - 14, .95, .95)
    if a.get("behind_head"):
        a["behind_head"](p)
    if a.get("collar", True):
        draw_collar(p, (hx + cx) / 2 - 2, max(hy + 82, (hy + cy) / 2 + 28), 46, a.get("swing", 0), -6)
    draw_head(p, hx, hy, a["face"])
    if a.get("front"):
        a["front"](p)


def pose_curl(p, a):
    br = a.get("breath", 0)
    put(p, "curl", 270, 398 - br * 2, 0, 1 + br * .008, 1 + br * .03)
    put(p, "haunch", 344, 412 - br, -30, 1.15, 1.0)
    put(p, "paw", 226, 456, 6, 1.0, .9)
    f = dict(a["face"], scale=.86, tilt=-9 + a.get("tilt", 0))
    draw_head(p, 172, 376 - br * 1.6, f)
    draw_tail(p, ((398, 424), (418, 474), (320, 476), (238 + a.get("tail", 0) * 5, 452)), 15, 20)


def pose_loaf(p, a):
    br = a.get("breath", 0)
    draw_tail(p, ((342, 430), (404, 452), (410, 400), (388 + a.get("tail", 0) * 8, 378)))
    put(p, "loaf", 256, 402 - br * 2, 0, 1 + br * .01, 1 + br * .028)
    for s in (-1, 1):
        put(p, "paw", 256 + s * 38, 458, 0, 1.05, .8)
    f = dict(a["face"], scale=.94, tilt=a.get("tilt", 0))
    draw_head(p, 256, 366 - br * 2.2, f)


POSES = {"sit": pose_sit, "dangle": pose_dangle, "side": pose_side, "curl": pose_curl, "loaf": pose_loaf}


def render(spec) -> Image.Image:
    """spec: {'pose','args', 'y' (jump), 'squash', 'flip', 'over', 'under', 'lean'} -> SIZE x SIZE RGBA."""
    img = new_image(SIZE, SIZE)
    p = hq(QPainter(img))
    p.scale(S, S)
    if spec.get("back"):
        spec["back"](p)
    p.save()
    if spec.get("clip"):  # everything below this line is hidden, e.g. inside a box
        p.setClipRect(QRectF(0, 0, SIZE, spec["clip"]))
    jump, sq = spec.get("y", 0), spec.get("squash", 0)
    p.translate(256, GROUND)
    p.rotate(spec.get("lean", 0))
    p.scale(1 + sq * .5, 1 - sq)
    p.translate(-256, -GROUND - jump)
    if spec.get("under"):
        spec["under"](p)
    POSES[spec["pose"]](p, spec["args"])
    if spec.get("over"):
        spec["over"](p)
    p.restore()
    if spec.get("top"):
        spec["top"](p)
    p.end()
    if ANCHORS is not None:
        return None
    im = to_pil(img)
    # A soft mauve contour keeps a white cat readable on white windows.
    a = im.getchannel("A").point(lambda v: 255 if v > 200 else 0)
    ring = a.filter(ImageFilter.GaussianBlur(2.0 * S)).point(lambda v: min(255, int(v * 2.4) if v > 8 else 0))
    contour = Image.new("RGBA", im.size, (158, 130, 170, 0))
    contour.putalpha(ring.point(lambda v: int(v * .72)))
    shadow = QImage(im.width, im.height, QImage.Format_ARGB32_Premultiplied)
    shadow.fill(Qt.transparent)
    sp = hq(QPainter(shadow))
    sp.scale(S, S)
    w = spec.get("shadow", 118) * (1 - min(.5, max(0, jump) / 130))
    sx = spec.get("shadow_x", 256)
    al = spec.get("shadow_a", 1.0) * (1 - min(.7, max(0, jump) / 90))
    sp.translate(sx, GROUND + 4)
    sp.scale(1, .11)
    g = QRadialGradient(QPointF(0, 0), w)
    g.setColorAt(0, QColor(96, 74, 120, int(105 * al)))
    g.setColorAt(.6, QColor(96, 74, 120, int(55 * al)))
    g.setColorAt(1, QColor(96, 74, 120, 0))
    sp.setPen(Qt.NoPen)
    sp.setBrush(QBrush(g))
    sp.drawEllipse(QPointF(0, 0), w, w)
    sp.end()
    out = Image.alpha_composite(to_pil(shadow), contour)
    out = Image.alpha_composite(out, im).resize((SIZE, SIZE), Image.LANCZOS)
    return out.transpose(Image.FLIP_LEFT_RIGHT) if spec.get("flip") else out


# ---------------------------------------------------------------- props for the 1.1 animations
def draw_butterfly(p, x, y, flap, rot):
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    for s in (-1, 1):
        p.save()
        p.scale(s * (.35 + .65 * flap), 1)
        for (cx, cy, rx, ry), c in (((17, -9, 16, 13), (196, 170, 250)), ((13, 10, 11, 10), (255, 178, 206))):
            g = QRadialGradient(QPointF(cx - 6, cy), rx * 1.5)
            g.setColorAt(0, QColor(255, 240, 250))
            g.setColorAt(1, qc(c))
            p.setPen(QPen(QColor(132, 104, 190), 1.6))
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), rx, ry)
        p.restore()
    p.setPen(QPen(QColor(92, 70, 120), 4, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(0, -8), QPointF(0, 11))
    p.setPen(QPen(QColor(92, 70, 120), 1.5, Qt.SolidLine, Qt.RoundCap))
    p.drawLine(QPointF(0, -9), QPointF(-6, -18))
    p.drawLine(QPointF(0, -9), QPointF(6, -18))
    p.restore()


def draw_box(p, pop, front):
    if pop <= .02:
        return
    p.save()
    p.translate(256, GROUND)
    p.scale(pop, pop)
    edge = QPen(QColor(176, 124, 84), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(edge)
    if not front:
        p.setBrush(QColor(190, 138, 96))
        p.drawPolygon(QPolygonF([QPointF(-122, -112), QPointF(122, -112), QPointF(108, -138), QPointF(-108, -138)]))
    else:
        g = QLinearGradient(0, -112, 0, 4)
        g.setColorAt(0, QColor(240, 200, 156))
        g.setColorAt(1, QColor(220, 170, 122))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(-122, -112, 244, 116), 6, 6)
        p.setBrush(QColor(247, 214, 174))
        for s in (-1, 1):
            p.drawPolygon(QPolygonF([QPointF(s * 122, -112), QPointF(s * 108, -138), QPointF(s * 150, -128), QPointF(s * 166, -98)]))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(250, 226, 192, 150))
        p.drawRect(QRectF(-17, -111, 34, 114))
        p.setPen(QPen(QColor(206, 92, 128), 2))
        p.setBrush(QColor(255, 150, 182))
        p.drawPath(heart_path(0, -52, 17))
    p.restore()


def draw_post(p, x, pop):
    if pop <= .02:
        return
    p.save()
    p.translate(x, GROUND)
    p.scale(pop, pop)
    p.setPen(QPen(QColor(198, 112, 150), 2))
    g = QLinearGradient(-60, 0, 60, 0)
    g.setColorAt(0, QColor(255, 206, 222))
    g.setColorAt(1, QColor(244, 150, 184))
    p.setBrush(g)
    p.drawRoundedRect(QRectF(-58, -16, 116, 22), 10, 10)
    r = QLinearGradient(-22, 0, 22, 0)
    r.setColorAt(0, QColor(238, 212, 172))
    r.setColorAt(.4, QColor(250, 232, 200))
    r.setColorAt(1, QColor(206, 168, 122))
    p.setPen(QPen(QColor(178, 136, 92), 2))
    p.setBrush(r)
    p.drawRoundedRect(QRectF(-21, -268, 42, 254), 8, 8)
    p.setPen(QPen(QColor(186, 146, 102, 150), 1.8, Qt.SolidLine, Qt.RoundCap))
    for i in range(21):
        p.drawLine(QPointF(-19, -258 + i * 12), QPointF(19, -252 + i * 12))
    p.setPen(QPen(QColor(198, 112, 150), 2))
    p.setBrush(g)
    p.drawEllipse(QPointF(0, -276), 34, 14)
    p.restore()
