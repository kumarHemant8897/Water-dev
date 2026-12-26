"""Little floating things: hearts, water drops, Zzz and sparkles."""
from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, Qt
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


def star_path(x, y, s) -> QPainterPath:
    p = QPainterPath(QPointF(x, y - s))
    for i in range(1, 5):
        a = -math.pi / 2 + i * math.pi / 2
        p.quadTo(QPointF(x, y), QPointF(x + s * math.cos(a), y + s * math.sin(a)))
    return p


COLORS = {"heart": ["#ff7fa8", "#ff9fbe", "#f56a98", "#ffb6cd"], "drop": ["#7cc8f5", "#a4dcfb"],
          "star": ["#ffd66e", "#ffb6cd", "#c6b4ff"], "zzz": ["#8e7cc3"]}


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


class ParticleSystem:
    LIMIT = 40

    def __init__(self):
        self.items: list[Particle] = []

    def burst(self, kind, x, y, scale, count):
        for i in range(min(count, self.LIMIT - len(self.items))):
            p = Particle(kind, x, y, scale)
            p.age = -i * .07  # staggered
            self.items.append(p)

    def step(self, dt):
        for p in self.items:
            p.age += dt
            if p.age > 0:
                p.x += (p.vx + math.sin(p.age * 4 + p.phase) * p.size * .7) * dt
                p.y += p.vy * dt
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
            if p.kind == "heart":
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
