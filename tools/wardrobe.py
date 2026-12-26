"""Outfits (drawn in head or neck space, see anchors.json) and things for Mimi's home."""
import math
import os
import random
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

import cat_rig as R

ROOT = Path(__file__).resolve().parent.parent
BOX = (-170, -240, 340, 360)  # x, y, w, h of every outfit image around its anchor


def grad(c1, c2, y0, y1, x0=0, x1=0):
    g = QLinearGradient(x0, y0, x1, y1)
    g.setColorAt(0, QColor(c1))
    g.setColorAt(1, QColor(c2))
    return g


def fluff(p, x0, x1, y, r, curve, seed):
    rnd = random.Random(seed)
    for i in range(70):
        t = i / 69
        x = x0 + (x1 - x0) * t
        yy = y + curve * (1 - (2 * t - 1) ** 2)
        for _ in range(4):
            a = rnd.uniform(0, 6.28)
            c = R.mix((255, 255, 255), (222, 214, 234), max(0, math.sin(a)) * .9)
            R.tuft(p, x + math.cos(a) * r * .3, yy + math.sin(a) * r * .3, math.cos(a), math.sin(a), r * rnd.uniform(.7, 1.1), r * .7, R.qc(c))


def party_hat(p):
    c = QPainterPath(QPointF(-42, -84))
    c.quadTo(0, -70, 42, -84)
    c.lineTo(0, -190)
    c.closeSubpath()
    p.setPen(QPen(QColor("#d9629a"), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(grad("#ffc2dc", "#ff8fb8", -190, -76))
    p.drawPath(c)
    p.save()
    p.setClipPath(c)
    p.setPen(QPen(QColor("#fff3b8"), 8))
    for k in range(4):
        p.drawLine(QPointF(-60, -84 - k * 34), QPointF(60, -112 - k * 34))
    p.restore()
    for i in range(26):
        a = i * 2 * math.pi / 26
        R.tuft(p, 0, -192, math.cos(a), math.sin(a), 19, 7, QColor(["#b9a6f2", "#8fd0f7", "#ffd66e"][i % 3]))


def santa_hat(p):
    c = QPainterPath(QPointF(-74, -72))
    c.cubicTo(-66, -150, -10, -200, 40, -178)
    c.cubicTo(84, -164, 112, -132, 112, -104)
    c.cubicTo(92, -120, 80, -124, 66, -122)
    c.cubicTo(74, -104, 76, -88, 74, -72)
    c.closeSubpath()
    p.setPen(QPen(QColor("#b83a56"), 2.4))
    p.setBrush(grad("#ff7288", "#d8405e", -190, -72))
    p.drawPath(c)
    fluff(p, -84, 84, -76, 16, -12, 4)
    for i in range(60):
        a = i * 2.4
        R.tuft(p, 113 + math.cos(a) * 6, -98 + math.sin(a) * 6, math.cos(a), math.sin(a), 13, 8, R.qc(R.mix((255, 255, 255), (222, 214, 234), max(0, math.sin(a)))))


def crown(p):
    c = QPainterPath(QPointF(-46, -78))
    for x, y in ((-54, -136), (-26, -112), (0, -150), (26, -112), (54, -136), (46, -78)):
        c.lineTo(x, y)
    c.quadTo(0, -66, -46, -78)
    p.setPen(QPen(QColor("#cf9428"), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(grad("#ffeaa0", "#f6bd4a", -150, -70))
    p.drawPath(c)
    for x, y, col in ((-54, -138, "#ff9fbe"), (0, -152, "#8fd0f7"), (54, -138, "#ff9fbe")):
        p.setBrush(QColor(col))
        p.drawEllipse(QPointF(x, y), 6, 6)
    p.setBrush(QColor("#f56a98"))
    p.drawPath(R.heart_path(0, -92, 9))


def flower(p, x, y, r, col, rot):
    p.save()
    p.translate(x, y)
    p.rotate(rot)
    p.setPen(QPen(QColor(col).darker(118), 1.4))
    for i in range(5):
        p.save()
        p.rotate(i * 72)
        p.setBrush(QColor(col))
        p.drawEllipse(QPointF(0, -r * .62), r * .46, r * .56)
        p.restore()
    p.setBrush(QColor("#ffd66e"))
    p.drawEllipse(QPointF(0, 0), r * .34, r * .34)
    p.restore()


def flower_crown(p):
    pts = [(-84, -58), (-58, -78), (-30, -91), (0, -96), (30, -91), (58, -78), (84, -58)]
    p.setPen(Qt.NoPen)
    for i, (x, y) in enumerate(pts):
        for d in (-1, 1):
            p.save()
            p.translate(x + d * 13, y + 7)
            p.rotate(d * 58 + x * .3)
            p.setBrush(QColor("#a5d8ac" if d > 0 else "#86c495"))
            p.drawEllipse(QPointF(0, -9), 6, 12)
            p.restore()
    for i, (x, y) in enumerate(pts):
        flower(p, x, y, 21 if i % 2 else 25, ["#ffb3cd", "#ffffff", "#cdbcff", "#ffc9a8"][i % 4], i * 25)


def ribbon(p):
    p.save()
    p.translate(62, -88)
    p.rotate(24)
    for s in (-1, 1):
        b = QPainterPath(QPointF(0, 0))
        b.cubicTo(s * 14, -30, s * 48, -34, s * 50, -8)
        b.cubicTo(s * 54, 14, s * 46, 30, s * 34, 28)
        b.cubicTo(s * 20, 26, s * 8, 14, 0, 0)
        p.setPen(QPen(QColor("#d85688"), 2.2))
        p.setBrush(grad("#ffb0cb", "#f4749f", -30, 28))
        p.drawPath(b)
        p.setPen(QPen(QColor(216, 86, 136, 150), 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(s * 12, 0), QPointF(s * 30, -4))
    p.setPen(QPen(QColor("#d85688"), 2.2))
    p.setBrush(QColor("#ff9fbe"))
    p.drawEllipse(QPointF(0, 0), 11, 12)
    p.restore()


def glasses(p):
    p.setPen(QPen(QColor("#8a5a78"), 5))
    p.setBrush(QColor(190, 226, 255, 46))
    for s in (-1, 1):
        p.drawEllipse(QPointF(s * 45, 10), 38, 37)
    p.setBrush(Qt.NoBrush)
    b = QPainterPath(QPointF(-9, 6))
    b.quadTo(0, -4, 9, 6)
    p.drawPath(b)
    p.setPen(QPen(QColor(255, 255, 255, 170), 4, Qt.SolidLine, Qt.RoundCap))
    for s in (-1, 1):
        p.drawArc(QRectF(s * 45 - 29, -19, 58, 58), 118 * 16, 32 * 16)


def headphones(p):
    a = QPainterPath(QPointF(-112, 6))
    a.cubicTo(-108, -148, 108, -148, 112, 6)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#8f7ad6"), 15, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(a)
    p.setPen(QPen(QColor("#c6b7ff"), 8, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(a)
    for s in (-1, 1):
        p.setPen(QPen(QColor("#7c67c4"), 2.4))
        p.setBrush(grad("#d5c9ff", "#a48fe8", -26, 44))
        p.drawRoundedRect(QRectF(s * 112 - 19, -28, 38, 72), 18, 18)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ff9fbe"))
        p.drawPath(R.heart_path(s * 112, 8, 9))


def scarf(p):  # neck space
    p.setPen(QPen(QColor("#4f94c9"), 2.4))
    p.save()
    p.translate(30, 20)
    p.rotate(-10)
    p.setBrush(grad("#a9dcfa", "#79bbe8", 0, 76))
    p.drawRoundedRect(QRectF(-15, 0, 32, 70), 7, 7)
    p.setPen(QPen(QColor("#ffffff"), 5))
    for y in (36, 50):
        p.drawLine(QPointF(-12, y), QPointF(14, y))
    p.setPen(QPen(QColor("#4f94c9"), 3, Qt.SolidLine, Qt.RoundCap))
    for x in range(-11, 16, 6):
        p.drawLine(QPointF(x, 71), QPointF(x, 80))
    p.restore()
    p.setPen(QPen(QColor("#4f94c9"), 2.4))
    b = QPainterPath(QPointF(-72, -20))
    b.cubicTo(-50, 8, 50, 8, 72, -20)
    b.cubicTo(86, -4, 78, 18, 60, 24)
    b.cubicTo(30, 38, -30, 38, -60, 24)
    b.cubicTo(-78, 18, -86, -4, -72, -20)
    p.setBrush(grad("#c0e6fc", "#7fc0ec", -20, 34))
    p.drawPath(b)
    p.setPen(QPen(QColor(255, 255, 255, 170), 3.4, Qt.SolidLine, Qt.RoundCap))
    for x in range(-54, 60, 18):
        k = 1 - (x / 80) ** 2
        p.drawLine(QPointF(x, -10 + 14 * k), QPointF(x + 4, 6 + 18 * k))


OUTFITS = {f.__name__: f for f in (ribbon, glasses, flower_crown, scarf, headphones, party_hat, santa_hat, crown)}


def cushion(p):
    p.setPen(QPen(QColor("#b79be6"), 2.6))
    p.setBrush(grad("#e9ddff", "#c5aef2", -34, 40))
    c = QPainterPath(QPointF(-176, 6))
    c.cubicTo(-176, -40, 176, -40, 176, 6)
    c.cubicTo(184, 50, -184, 50, -176, 6)
    p.drawPath(c)
    p.setPen(Qt.NoPen)
    g = QRadialGradient(QPointF(0, -8), 150)
    g.setColorAt(0, QColor("#fff4fa"))
    g.setColorAt(1, QColor("#ffd3e4"))
    p.setBrush(g)
    p.drawEllipse(QPointF(0, -8), 146, 19)
    for i in range(-4, 5):
        p.setBrush(QColor(255, 255, 255, 190))
        p.drawPath(R.heart_path(i * 36, 25 - abs(i) * 1.6, 5.5))


def tree_post(p):
    R.draw_post(p, 0, 1)
    p.setPen(QPen(QColor(150, 110, 190), 2))
    p.drawLine(QPointF(26, R.GROUND - 270), QPointF(34, R.GROUND - 216))
    R.draw_yarn(p, 35, R.GROUND - 204, 13, 20)


def diya(p):
    g = QRadialGradient(QPointF(0, -34), 60)
    g.setColorAt(0, QColor(255, 214, 110, 150))
    g.setColorAt(1, QColor(255, 190, 80, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawEllipse(QPointF(0, -34), 60, 60)
    p.setBrush(QColor("#ffb43c"))
    p.drawPath(flame(0, -30, 15))
    p.setBrush(QColor("#fff0a8"))
    p.drawPath(flame(0, -25, 8))
    b = QPainterPath(QPointF(-40, -14))
    b.cubicTo(-24, 24, 24, 24, 40, -14)
    b.cubicTo(20, -6, -20, -6, -40, -14)
    p.setPen(QPen(QColor("#a4502c"), 2.2))
    p.setBrush(grad("#ee9a62", "#c4683c", -14, 16))
    p.drawPath(b)
    p.setPen(Qt.NoPen)
    for i in range(-2, 3):
        p.setBrush(QColor("#ffe08a"))
        p.drawEllipse(QPointF(i * 11, 3 - abs(i) * 2), 2.8, 2.8)


def flame(x, y, s):
    f = QPainterPath(QPointF(x, y - s * 1.7))
    f.cubicTo(x + s * .5, y - s * .8, x + s, y - s * .2, x + s * .7, y + s * .6)
    f.cubicTo(x + s * .4, y + s * 1.2, x - s * .4, y + s * 1.2, x - s * .7, y + s * .6)
    f.cubicTo(x - s, y - s * .2, x - s * .5, y - s * .8, x, y - s * 1.7)
    return f


def paint(fn, x, y, w, h, path, scale=1.4):
    img = R.new_image(w, h)
    p = R.hq(QPainter(img))
    p.scale(R.S, R.S)
    p.translate(-x, -y)
    fn(p)
    p.end()
    R.to_pil(img).resize((int(w * scale), int(h * scale)), Image.LANCZOS).save(path, quality=90)


_app = None


def main():
    global _app
    _app = QGuiApplication.instance() or QGuiApplication([])
    out = ROOT / "assets" / "outfits"
    home = ROOT / "assets" / "home"
    out.mkdir(exist_ok=True)
    home.mkdir(exist_ok=True)
    for n, f in OUTFITS.items():
        paint(f, *BOX, out / f"{n}.webp")
    paint(cushion, -190, -50, 380, 100, home / "cushion.webp")
    paint(tree_post, -70, R.GROUND - 300, 140, 312, home / "post.webp")
    paint(diya, -64, -98, 128, 124, home / "diya.webp")
    paint(lambda p: R.draw_yarn(p, 0, 0, 31, 20), -36, -36, 72, 72, home / "yarn.webp", 2)


if __name__ == "__main__":
    main()
