"""Frame playback: a lazily filled, memory-capped frame cache and a priority based state machine."""
from __future__ import annotations

import json
import time
from collections import OrderedDict

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap

from utils.system_utils import log, resource_path

IDLE, AMBIENT, ACTION, REMINDER, DRAG = 0, 10, 30, 50, 60


class AnimationLibrary:
    """Decodes frames on demand at the size actually shown on screen."""

    def __init__(self, cache_mb=48, folder="cat"):
        self.root = resource_path("assets", folder)
        anchors = self.root / "anchors.json"  # where outfits go
        self.anchors = json.loads(anchors.read_text()) if anchors.exists() else {}
        self.states = json.loads((self.root / "manifest.json").read_text())
        self.limit = cache_mb * 1024 * 1024
        self._cache: OrderedDict = OrderedDict()
        self.bytes = 0
        self._px = 0

    def frame(self, state, index, px) -> QPixmap:
        if px != self._px:
            self.clear()
            self._px = px
        key = (state, index)
        pm = self._cache.get(key)
        if pm is not None:
            self._cache.move_to_end(key)
            return pm
        img = QImage(str(self.root / state / f"{index:03d}.webp"))
        if img.isNull():
            log.error("Missing frame %s/%s", state, index)
            img = QImage(px, px, QImage.Format_ARGB32_Premultiplied)
            img.fill(Qt.transparent)
        elif img.width() != px:
            img = img.convertToFormat(QImage.Format_ARGB32_Premultiplied).scaled(
                px, px, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pm = QPixmap.fromImage(img)
        self._cache[key] = pm
        self.bytes += px * px * 4
        while self.bytes > self.limit and len(self._cache) > 1:
            self._cache.popitem(last=False)
            self.bytes -= px * px * 4
        return pm

    def clear(self):
        self._cache.clear()
        self.bytes = 0


class AnimationManager(QObject):
    """Exactly one state plays at a time. A request is refused while something more important plays."""
    frame_changed = Signal()
    state_changed = Signal(str, str)  # old, new
    finished = Signal(str)

    FADE = 0.17

    def __init__(self, library: AnimationLibrary, clock=time.perf_counter, parent=None):  # one per cat
        super().__init__(parent)
        self.lib, self.clock = library, clock
        self.base = "idle"
        self.state, self.priority = "idle", IDLE
        self.index = 0
        self.previous = None  # (state, index, flipped) used for the cross-fade
        self.flipped = False
        self.reduced = False
        self._start = clock()
        self._loops = 1
        self._rate = 1.0
        self._on_done = None
        self._running = False
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.timeout.connect(self.tick)

    def _fps(self):
        fps = self.lib.states[self.state]["fps"] * self._rate
        return fps * .6 if self.reduced and self.state in ("idle", "sleeping", "sleeping_loaf") else fps

    def info(self):
        return self.lib.states[self.state]

    def start(self):
        self._running = True
        self._retime()

    def stop(self):
        self._running = False
        self._timer.stop()

    def _retime(self):
        if self._running:
            fps = 30 if self.fade() < 1 else self._fps()
            ms = int(1000 / fps)
            if not self._timer.isActive() or self._timer.interval() != ms:
                self._timer.start(ms)

    def fade(self) -> float:
        """0..1 progress of the blend from the previous pose."""
        if self.previous is None:
            return 1.0
        t = (self.clock() - self._start) / self.FADE
        return min(1.0, t)

    def play(self, state, priority=ACTION, on_done=None, loops=1, flip=False, rate=1.0) -> bool:
        if priority < self.priority:
            return False
        self._rate = rate
        self._enter(state, priority, on_done, loops, flip)
        return True

    def release(self, state):
        """End a held (looping) state such as attention or dragged."""
        if self.state == state and self.priority > IDLE:
            self._to_base()

    def set_base(self, state):
        self.base = state
        if self.priority == IDLE and self.state != state:
            self._to_base()

    def _to_base(self):
        self._rate = 1.0
        self._enter(self.base, IDLE, None, 0, False)

    def _enter(self, state, priority, on_done, loops, flip):
        old = self.state
        self.previous = (self.state, self.index, self.flipped)
        self.state, self.priority, self._on_done, self._loops, self.flipped = state, priority, on_done, loops, flip
        self.index, self._start = 0, self.clock()
        self._retime()
        self.state_changed.emit(old, state)
        self.frame_changed.emit()

    def tick(self):
        info = self.lib.states[self.state]
        n = info["frames"]
        i = int((self.clock() - self._start) * self._fps())
        fading = self.previous is not None
        if fading and self.fade() >= 1:
            self.previous = None
            self._retime()
        if not info["loop"] and i >= n * self._loops:
            done, state = self._on_done, self.state
            self._to_base()
            self.finished.emit(state)
            if done:
                done()
            return
        i %= n
        if i != self.index or fading:
            self.index = i
            self.frame_changed.emit()
