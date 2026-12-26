"""Mochi, the optional second kitten."""
from __future__ import annotations

import random

from PySide6.QtCore import QObject, QPoint, QTimer

from core.animation_manager import ACTION, AMBIENT, DRAG, IDLE, AnimationLibrary, AnimationManager
from ui.cat_widget import CatWidget
from utils import screen_utils

LINES = ["Mrrp! 🧡", "Hehe, hi!", "Again! Again!", "{cat} is my best friend. And you! 🧡"]


class Friend(QObject):
    SCALE = .78

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.anim = AnimationManager(AnimationLibrary(cache_mb=20, folder="friend"))
        self.anim.reduced = app.settings.get("animations.reduced")
        self.cat = CatWidget(self.anim, app.settings, size=self._size(), title="Mochi")
        self._x = self._last = 0.0
        self._spot = None
        self._wait = 6
        c = self.cat
        c.clicked.connect(self.pet)
        c.double_clicked.connect(self.pet)
        c.menu_requested.connect(app._context_menu)
        c.drag_started.connect(lambda: (self._stop_walk(), self.anim.play("happy", DRAG, loops=99)))
        c.drag_ended.connect(self._dropped)
        c.moved.connect(app.bubble.reposition)
        self._tick = QTimer(self, interval=1000)
        self._tick.timeout.connect(self.think)
        self._step = QTimer(self, interval=25)
        self._step.timeout.connect(self._walk_step)

    def _size(self):
        return int(self.app.settings.get("general.cat_size") * self.SCALE)

    def spot(self) -> QPoint:
        """Next to Mimi's place, or wherever she was put."""
        a, s = self.app, self.app.cat.size_px
        off = a.store.get("friend_offset", None, list)
        if off and len(off) == 2 and all(isinstance(v, int) for v in off):
            p = a.home + QPoint(*off)
        else:
            side = -1 if a.home.x() > screen_utils.screen_area(a.home).center().x() else 1
            p = a.home + QPoint(int(side * s * 1.0), 0)
        return screen_utils.clamp_feet(p, self.cat.size_px)

    def show(self):
        if not self.cat.isVisible():
            self.cat.set_size(self._size())
            self.cat.move_feet(self.spot())
            self.anim.set_base("sleeping" if self.app.pet.asleep else "idle")
            self.cat.show()
            self.anim.start()
            self._tick.start()

    def hide(self):
        self._stop_walk()
        self._tick.stop()
        self.anim.stop()
        self.cat.hide()

    def close(self):
        self.cat.blockSignals(True)
        self.hide()
        self.cat.deleteLater()

    def refresh(self):
        self.anim.reduced = self.app.settings.get("animations.reduced")
        self.cat.set_size(self._size())
        self.cat.setWindowOpacity(self.app.settings.get("general.opacity") / 100)
        self.cat.apply_flags()
        self._stop_walk()
        self.cat.move_feet(self.spot())

    def pet(self):
        self._stop_walk()
        if self.anim.play("petting", ACTION):
            self.cat.emit("heart", 5)
            self.app.pet.record("pet")
            if not self.app.reminder_active():
                line = random.choice(LINES).replace("{cat}", self.app.settings.get("general.cat_name"))
                self.app.bubble.say(line, 2.8, self.cat)

    def cheer(self):
        if self.cat.isVisible() and not self.app.pet.asleep and self.anim.play("happy", ACTION):
            self.cat.emit("heart", 3)

    def think(self):
        a = self.app
        self.anim.set_base("sleeping" if a.pet.asleep else "idle")
        if a.pet.asleep or self.anim.priority != IDLE or self.cat.dragging:
            return
        spot = self.spot()
        if (spot - self.cat.feet).manhattanLength() > self.cat.size_px * .3 and not a.cat.dragging:
            if abs(spot.y() - self.cat.feet.y()) > 3:
                self.cat.move_feet(QPoint(self.cat.feet.x(), spot.y()))
            return self._walk(spot.x())
        self._wait -= 1
        if self._wait <= 0 and a.settings.get("animations.random_movement"):
            self._wait = random.randint(14, 50) // a.settings.get("animations.frequency") + 6
            self.anim.play(random.choice(["look_left", "look_right", "look_right", "look_left", "playing", "happy"]
                                         if not self.anim.reduced else ["look_left", "look_right"]), AMBIENT)

    def _walk(self, x):
        if self.anim.play("walking", AMBIENT, flip=x < self.cat.feet.x()):
            self._spot, self._x, self._last = x, float(self.cat.feet.x()), self.anim.clock()
            self._step.start()

    def _walk_step(self):
        if self.anim.state != "walking":
            return self._step.stop()
        now = self.anim.clock()
        dt, self._last = min(.1, now - self._last), now
        d, v = self._spot - self._x, self.cat.size_px * .21 * dt
        if abs(d) <= v:
            self.cat.move_feet(QPoint(int(self._spot), self.cat.feet.y()))
            return self._stop_walk()
        self._x += v if d > 0 else -v
        self.cat.move_feet(QPoint(round(self._x), self.cat.feet.y()))

    def _stop_walk(self):
        self._step.stop()
        self.anim.release("walking")

    def _dropped(self):
        self.anim.release("happy")
        d = self.cat.feet - self.app.home
        self.app.store.update(friend_offset=[d.x(), d.y()])
