"""The transparent, frameless window Mimi lives in."""
from __future__ import annotations

import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QPainter, QPixmap, QTransform
from PySide6.QtWidgets import QApplication, QWidget

from utils import screen_utils
from utils.animation_utils import FALLING, ParticleSystem
from utils.system_utils import resource_path

OUTFIT_BOX = (-170, -240, 340, 360)  # must match tools/wardrobe.py


class CatWidget(QWidget):
    clicked = Signal()
    click_settled = Signal()  # single click confirmed (no double click followed)
    double_clicked = Signal()
    menu_requested = Signal(QPoint)
    drag_started = Signal()
    drag_ended = Signal()
    moved = Signal()

    HEAD_ROOM, SIDE_ROOM = .30, .12  # extra space for hearts, relative to the cat
    FOOT = .925  # ground line inside a frame

    def __init__(self, anim, settings, size=None, title="Mimi"):
        super().__init__(None)
        self.anim, self.settings = anim, settings
        self.size_px = size or settings.get("general.cat_size")
        self.outfit, self._wear = "none", {}
        self.feet = QPoint(0, 0)
        self.particles = ParticleSystem()
        self.dragging = False
        self._press = None
        self._double = False
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle(title)
        self.setAccessibleName(f"{title} the desktop cat")
        self.setCursor(Qt.OpenHandCursor)
        self.apply_flags()
        self.setWindowOpacity(settings.get("general.opacity") / 100)
        self._resize()
        anim.frame_changed.connect(self.update)
        self._particle_timer = QTimer(self, interval=33)
        self._particle_timer.timeout.connect(self._step_particles)
        self._pt = 0.0
        self._settle = QTimer(self, singleShot=True)
        self._settle.timeout.connect(self.click_settled)

    def apply_flags(self):
        """Never takes focus, never appears in the taskbar or Alt+Tab."""
        visible = self.isVisible()
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus
        if self.settings.get("general.always_on_top"):
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if visible:
            self.show()

    # -- geometry ---------------------------------------------------------
    def _resize(self):
        s = self.size_px
        self.setFixedSize(int(s * (1 + 2 * self.SIDE_ROOM)), int(s * (1 + self.HEAD_ROOM)))
        self.move_feet(self.feet)

    def set_size(self, s):
        self.size_px = s
        self._resize()
        self.update()

    def move_feet(self, p: QPoint):
        """`feet` is the point on the ground between her paws, in desktop coordinates."""
        self.feet = QPoint(p)
        s = self.size_px
        self.move(p.x() - self.width() // 2, p.y() - int(s * (self.HEAD_ROOM + self.FOOT)))
        self.moved.emit()

    def top_center(self) -> QPoint:
        tall = .56 if self.anim.state.startswith("sleeping") else .80
        if self.outfit in ("party_hat", "santa_hat", "crown"):
            tall += {"party_hat": .16, "santa_hat": .08, "crown": .06}[self.outfit]
        return self.feet - QPoint(0, int(self.size_px * tall))

    def face_left(self) -> bool:
        """Face the roomier side of the screen."""
        return self.feet.x() > screen_utils.screen_area(self.feet).center().x()

    # -- drawing ----------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        s = self.size_px
        px = round(s * self.devicePixelRatioF())
        rect = QRectF(s * self.SIDE_ROOM, s * self.HEAD_ROOM, s, s)
        a = self.anim
        fade = a.fade()
        if a.previous and fade < 1:
            # additive blend of two premultiplied sprites = true cross-dissolve, with no see-through dip
            self._sprite(p, rect, *a.previous, px, 1 - fade)
            p.setCompositionMode(QPainter.CompositionMode_Plus)
            self._sprite(p, rect, a.state, a.index, a.flipped, px, fade)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        else:
            self._sprite(p, rect, a.state, a.index, a.flipped, px, 1)
        self.particles.draw(p)

    def _sprite(self, p, rect, state, index, flip, px, opacity):
        pm = self.anim.lib.frame(state, index, px)
        if self.outfit != "none":
            pm = self._dressed(pm, state, index, px)
            rect = QRectF(rect.left(), rect.top() - rect.height() * self.HEAD_ROOM, rect.width(), rect.height() * (1 + self.HEAD_ROOM))
        p.save()
        p.setOpacity(opacity)
        if flip:
            p.translate(self.width(), 0)
            p.scale(-1, 1)
            rect = QRectF(self.width() - rect.right(), rect.top(), rect.width(), rect.height())
        p.drawPixmap(rect, pm, QRectF(pm.rect()))
        p.restore()

    def set_outfit(self, name):
        if name != self.outfit:
            self.outfit, self._wear = name, {}
            self.update()

    def _dressed(self, frame, state, index, px) -> QPixmap:
        """The frame with her outfit on, with extra room on top for hats."""
        room = px * self.HEAD_ROOM
        out = QPixmap(px, round(px + room))
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, round(room), frame)
        a = self.anim.lib.anchors.get(state, [{}])[index % len(self.anim.lib.anchors.get(state, [{}]))]
        neck = self.outfit == "scarf"
        if ("neck" if neck else "head") in a:
            x, y, w, h = OUTFIT_BOX
            k = px / 512
            if px not in self._wear:  # scaled once per size
                src = QPixmap(str(resource_path("assets", "outfits", f"{self.outfit}.webp")))
                self._wear = {px: src.scaled(round(w * k * 1.2), round(h * k * 1.2), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)}
            m = a["neck"] if neck else a["head"]
            p.translate(0, room)
            p.scale(k, k)
            p.setTransform(QTransform(*m[:6]), True)
            if not neck:
                turn, nod = m[6:]
                p.translate(*((turn * 22, nod * 12) if self.outfit == "glasses" else (turn * 7, nod * 3)))
            pm = self._wear[px]
            p.drawPixmap(QRectF(x, y, w, h), pm, QRectF(pm.rect()))
        p.end()
        return out

    # -- particles --------------------------------------------------------
    def emit(self, kind, count=6):
        if not self.isVisible():
            return
        if self.settings.get("animations.reduced"):
            count = max(1, count // 3)
        s = self.size_px
        x, y = self.width() / 2, s * (self.HEAD_ROOM + .34)
        if kind in FALLING:
            y = s * .08
        if kind == "zzz":
            x, y = self.width() * (.44 if self.anim.state == "sleeping" else .66), s * (self.HEAD_ROOM + .52)
        if kind == "drop":  # beside her rather than on her forehead
            for side in (-1, 1):
                self.particles.burst(kind, x + side * s * .42, y - s * .06, s * .8, max(1, count // 2))
        else:
            self.particles.burst(kind, x, y, s, count)
        if not self._particle_timer.isActive():
            self._pt = time.perf_counter()
            self._particle_timer.start()

    def _step_particles(self):
        now = time.perf_counter()
        self.particles.step(min(.1, now - self._pt))
        self._pt = now
        if not self.particles.items:
            self._particle_timer.stop()
        self.update()

    def hideEvent(self, e):
        self.particles.items.clear()
        self._particle_timer.stop()
        super().hideEvent(e)

    # -- mouse ------------------------------------------------------------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._press = (e.globalPosition().toPoint(), QPoint(self.feet))
            self._double = False

    def mouseMoveEvent(self, e):
        if not self._press or not e.buttons() & Qt.LeftButton:
            return
        start, feet = self._press
        delta = e.globalPosition().toPoint() - start
        if not self.dragging and delta.manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
            self.setCursor(Qt.ClosedHandCursor)
            self._settle.stop()
            self.drag_started.emit()
        if self.dragging:
            self.move_feet(feet + delta)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pressed, self._press = self._press, None
        if self.dragging:
            self.dragging = False
            self.setCursor(Qt.OpenHandCursor)
            self.move_feet(screen_utils.clamp_feet(self.feet, self.size_px))
            self.drag_ended.emit()
        elif pressed and not self._double:
            self.clicked.emit()
            self._settle.start(QApplication.doubleClickInterval())

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._settle.stop()
            self._double = True
            self._press = None
            self.double_clicked.emit()

    def contextMenuEvent(self, e):
        self.menu_requested.emit(e.globalPos())
