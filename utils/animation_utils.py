"""Little floating things: hearts, water drops, Zzz and sparkles."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen


def heart_path(x, y, s) -> QPainterPath:
    h = QPainterPath(QPointF(x, y + s * .9))
    h.cubicTo(x - s * 1.5, y - s * .1, x - s * .75, y - s * 1.1, x, y - s * .35)
    h.cubicTo(x + s * .75, y - s * 1.1, x + s * 1.5, y - s * .1, x, y + s * .9)
    return h


def drop_path(x, y, s) -> QPainterPath:
    d = QPainterPath(QPointF(x, y - s * 1.35))
    d.cubicTo(x + s * .3, y - s * .6, x + s * .85, y - s * .2, x + s * .85, y + s * .3)
    d.cubicTo(x + s * .85, y + s * 1.25, x - s * .85, y + s * 1.25, x - s * .85, y + s * .3)
    d.cubicTo(x - s * .85, y - s * .2, x - s * .3, y - s * .6, x, y - s * 1.35)
    return d


def leaf_path(s) -> QPainterPath:
    p = QPainterPath(QPointF(0, -s))
    p.cubicTo(s * .9, -s * .4, s * .6, s * .6, 0, s)
    p.cubicTo(-s * .6, s * .6, -s * .9, -s * .4, 0, -s)
    return p


def star_path(x, y, s) -> QPainterPath:
    p = QPainterPath(QPointF(x, y - s))
    for i in range(1, 5):
        a = -math.pi / 2 + i * math.pi / 2
        p.quadTo(QPointF(x, y), QPointF(x + s * math.cos(a), y + s * math.sin(a)))
    return p


COLORS = {"heart": ["#ff7fa8", "#ff9fbe", "#f56a98", "#ffb6cd"], "drop": ["#7cc8f5", "#a4dcfb"],
          "star": ["#ffd66e", "#ffb6cd", "#c6b4ff"], "zzz": ["#8e7cc3"],
          "confetti": ["#ff8fb4", "#b9a6f2", "#8fd0f7", "#ffd66e", "#9fe0b4"], "snow": ["#cfe6fb", "#e4f1ff"],
          "petals": ["#ffc2d6", "#ffd7e4", "#ffb0ca"], "leaves": ["#f0a35c", "#e4804f", "#f3c469"]}
FALLING = ("snow", "petals", "leaves")


class Particle:
    __slots__ = ("kind", "x", "y", "vx", "vy", "size", "life", "age", "color", "phase")

    def __init__(self, kind, x, y, scale, rnd=random):
        self.kind, self.phase, self.age = kind, rnd.uniform(0, 6.28), 0.0
        self.x, self.y = x + rnd.uniform(-.24, .24) * scale, y + rnd.uniform(-.05, .05) * scale
        self.vx, self.vy = rnd.uniform(-.05, .05) * scale, -rnd.uniform(.16, .30) * scale
        self.size, self.life = rnd.uniform(.032, .058) * scale, rnd.uniform(1.3, 2.1)
        self.color = QColor(rnd.choice(COLORS[kind]))
        if kind == "zzz":
            self.x, self.y = x, y
            self.vx, self.vy, self.life, self.size = .05 * scale, -.13 * scale, 2.6, .085 * scale
        elif kind == "confetti":
            self.vx, self.vy = rnd.uniform(-.5, .5) * scale, -rnd.uniform(.35, .85) * scale
            self.life, self.size = rnd.uniform(1.6, 2.6), rnd.uniform(.02, .034) * scale
        elif kind in FALLING:
            self.x, self.y = x + rnd.uniform(-.55, .55) * scale, y
            self.vx, self.vy = rnd.uniform(-.03, .03) * scale, rnd.uniform(.16, .24) * scale
            self.life, self.size = rnd.uniform(3.8, 5.2), rnd.uniform(.018, .034) * scale


class ParticleSystem:
    LIMIT = 40

    def __init__(self):
        self.items: list[Particle] = []

    def burst(self, kind, x, y, scale, count):
        for i in range(min(count, self.LIMIT - len(self.items))):
            p = Particle(kind, x, y, scale)
            p.age = -i * (.5 if kind in FALLING else .02 if kind == "confetti" else .07)  # staggered
            self.items.append(p)

    def step(self, dt):
        for p in self.items:
            p.age += dt
            if p.age > 0:
                p.x += (p.vx + math.sin(p.age * 4 + p.phase) * p.size * .7) * dt
                p.y += p.vy * dt
                if p.kind == "confetti":
                    p.vy += p.size * 34 * dt
        self.items = [p for p in self.items if p.age < p.life]

    def draw(self, q: QPainter):
        for p in self.items:
            if p.age <= 0:
                continue
            t = p.age / p.life
            q.setOpacity(min(1, t * 7) * min(1, (1 - t) * 2.4))
            s = p.size * min(1, .4 + t * 5)
            q.setPen(QPen(QColor(255, 255, 255, 210), max(1.0, s * .16)))
            q.setBrush(p.color)
            if p.kind == "confetti" or p.kind in ("petals", "leaves"):
                q.save()
                q.translate(p.x, p.y)
                q.rotate(math.degrees(p.phase + p.age * (5 if p.kind == "confetti" else 1.3)))
                if p.kind == "confetti":
                    q.setPen(Qt.NoPen)
                    q.scale(1, max(.15, abs(math.cos(p.age * 6 + p.phase))))
                    q.drawRoundedRect(QRectF(-s, -s * .6, s * 2, s * 1.2), s * .2, s * .2)
                else:
                    q.setPen(QPen(p.color.darker(115), max(.8, s * .1)))
                    q.drawPath(leaf_path(s * 1.5))
                q.restore()
            elif p.kind == "snow":
                q.setPen(QPen(QColor(140, 180, 220, 170), max(.8, s * .16)))
                q.drawEllipse(QPointF(p.x, p.y), s * .8, s * .8)
            elif p.kind == "heart":
                q.drawPath(heart_path(p.x, p.y, s))
            elif p.kind == "drop":
                q.drawPath(drop_path(p.x, p.y, s))
            elif p.kind == "star":
                q.drawPath(star_path(p.x, p.y, s * 1.3))
            else:
                f = QFont("Segoe UI")
                f.setPixelSize(max(6, int(p.size * (.7 + t * .8))))
                f.setBold(True)
                path = QPainterPath()
                path.addText(p.x, p.y, f, "Z" if p.phase > 3 else "z")
                q.setPen(QPen(QColor(255, 255, 255, 230), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                q.setBrush(Qt.NoBrush)
                q.drawPath(path)
                q.fillPath(path, p.color)
        q.setOpacity(1)
