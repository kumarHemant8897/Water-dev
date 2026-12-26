"""Speech bubbles: small talk, and the water reminder with its button."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui import theme
from utils import screen_utils
from utils.animation_utils import drop_path


class SpeechBubble(QWidget):
    drank = Signal()  # the main button, whatever it says
    snoozed = Signal()
    closed = Signal(bool)  # True when it was a reminder that timed out or was dismissed

    M, TAIL = 12, 13  # shadow margin, tail length

    def __init__(self, on_top=True):
        super().__init__(None)
        self.is_reminder = self.show_drop = False
        self.below = False
        self._tail_x = 0
        self._cat = None
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Mimi says")
        self.apply_flags(on_top)
        self.setStyleSheet(theme.BUTTONS)
        self.label = QLabel(wordWrap=True, alignment=Qt.AlignCenter)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setFont(theme.font(15, QFont.DemiBold))
        self.label.setStyleSheet(f"color: {theme.INK};")
        self.button = QPushButton("I drank water!")
        self.button.setProperty("kind", "primary")
        self.later = QPushButton("In 10 min")
        self.later.setProperty("kind", "quiet")
        for b in (self.button, self.later):
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.NoFocus)
        self.button.clicked.connect(self._drank)
        self.later.clicked.connect(self._snooze)
        row = QHBoxLayout()
        row.setSpacing(2)
        row.addStretch()
        row.addWidget(self.button)
        row.addWidget(self.later)
        row.addStretch()
        self.box = QVBoxLayout(self)
        self.box.setSpacing(10)
        self.box.addWidget(self.label)
        self.box.addLayout(row)
        self._life = QTimer(self, singleShot=True)
        self._life.timeout.connect(self.dismiss)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setEasingCurve(QEasingCurve.OutCubic)
        self._fade.finished.connect(self._faded)
        self._closing = False
        self._drip = QTimer(self, interval=40)
        self._drip.timeout.connect(self._animate_drop)
        self._t0 = 0

    def apply_flags(self, on_top):
        visible = self.isVisible()
        flags = Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus
        if on_top:
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if visible:
            self.show()

    def say(self, text, seconds, cat, reminder=False, button="I drank water!", drop=True):
        if self.is_reminder and self.isVisible() and not self._closing and not reminder:
            return  # small talk never covers a reminder
        self._cat = cat
        self.is_reminder = reminder
        self.label.setText(text)
        self.button.setText(button)
        self.show_drop = reminder and drop
        self.button.setVisible(reminder)
        self.later.setVisible(reminder)
        fm = self.label.fontMetrics()
        self.label.setFixedWidth(min(250, max(150 if reminder else 60, fm.horizontalAdvance(text) + 10)))
        self.reposition(force=True)
        self._closing = False
        self._fade.stop()
        self._t0 = time.perf_counter()
        self._drip.start() if self.show_drop else self._drip.stop()
        self.setWindowOpacity(0)
        self.show()
        self._fade.setDuration(180)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.start()
        self._life.start(int(seconds * 1000))

    def _layout_for(self, below):
        m, side = self.M, 20
        drop = 34 if self.show_drop else 0
        top = m + 13 + drop + (self.TAIL if below else 0)
        self.box.setContentsMargins(m + side, top, m + side, m + 13 + (0 if below else self.TAIL))
        self.below = below
        self.box.activate()
        self.setFixedSize(self.box.totalSizeHint().width(), self.box.totalHeightForWidth(self.box.totalSizeHint().width())
                          if self.box.hasHeightForWidth() else self.box.totalSizeHint().height())

    def reposition(self, force=False):
        if not self._cat or not (force or self.isVisible()):
            return
        top = self._cat.top_center()
        area = screen_utils.screen_area(self._cat.feet)
        if force:
            self._layout_for(False)
        need_below = top.y() - self.height() < area.top()
        if force or need_below != self.below:
            self._layout_for(need_below)
        y = (self._cat.feet.y() - 4) if self.below else top.y() - self.height() + 4
        x = top.x() - self.width() // 2
        x = max(area.left(), min(area.right() - self.width(), x))
        y = max(area.top(), min(area.bottom() - self.height(), y))
        self._tail_x = max(44, min(self.width() - 44, top.x() - x))
        self.move(QPoint(x, y))
        self.update()

    def dismiss(self):
        if self._closing or not self.isVisible():
            return
        self._closing = True
        self._life.stop()
        self._drip.stop()
        was, self.is_reminder = self.is_reminder, False
        self._fade.stop()
        self._fade.setDuration(200)
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        self._fade.start()
        self.closed.emit(was)

    def _faded(self):
        if self._closing:
            self._closing = False
            self.hide()

    def _drank(self):
        if not self.is_reminder:
            return
        self.is_reminder = False  # guards against a double click counting twice
        self._drip.stop()
        self._life.stop()
        self.drank.emit()

    def _snooze(self):
        if self.is_reminder:
            self.is_reminder = False
            self.dismiss()
            self.snoozed.emit()

    def _animate_drop(self):
        self.update(QRect(0, 0, self.width(), self.box.contentsMargins().top()))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m, t = self.M, self.TAIL
        r = QRectF(m, m + (t if self.below else 0), self.width() - 2 * m, self.height() - 2 * m - t)
        x = self._tail_x
        body = QPainterPath()
        body.addRoundedRect(r, 20, 20)
        tail = QPainterPath()
        y, k = (r.top() + 1, -1) if self.below else (r.bottom() - 1, 1)
        tail.moveTo(x - 11, y)
        tail.quadTo(x - 3, y + k * t * .5, x, y + k * t)
        tail.quadTo(x + 3, y + k * t * .5, x + 11, y)
        tail.closeSubpath()
        body = body.united(tail)
        p.setPen(Qt.NoPen)
        for i in range(8, 0, -1):
            p.setBrush(QColor(130, 96, 160, int(3 + 14 * (1 - i / 8) ** 2)))
            p.drawRoundedRect(r.adjusted(-i, -i + 2, i, i + 2), 20 + i, 20 + i)
        g = QLinearGradient(r.topLeft(), r.bottomRight())
        g.setColorAt(0, QColor("#ffffff"))
        g.setColorAt(1, QColor("#eef7ff" if self.is_reminder else "#fff3f8"))
        p.setBrush(g)
        p.setPen(QPen(QColor("#f7c9dc"), 1.6))
        p.drawPath(body)
        if self.show_drop:
            self._paint_drop(p, r)

    def _paint_drop(self, p, r):
        a = time.perf_counter() - self._t0
        cx, cy = r.center().x(), r.top() + 26
        fall = min(1, a / .5)
        bounce = -26 * (1 - fall) ** 2 + (3 * math.sin(a * 4) if fall >= 1 else 0)
        ring = (a % 1.8) / 1.8
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(124, 200, 245, int(150 * (1 - ring))), 1.6))
        p.drawEllipse(QRectF(cx - 10 - 16 * ring, cy + 12 - 3 * ring, 20 + 32 * ring, 5 + 5 * ring))
        g = QLinearGradient(cx, cy - 16, cx, cy + 14)
        g.setColorAt(0, QColor("#c4ecff"))
        g.setColorAt(1, QColor("#58b1ee"))
        p.setPen(QPen(QColor("#4a9fdc"), 1.3))
        p.setBrush(g)
        p.drawPath(drop_path(cx, cy + bounce, 11.5))
        p.setPen(QPen(QColor("#2c5f8c"), 1.7, Qt.SolidLine, Qt.RoundCap))  # a tiny smile
        p.drawPoint(int(cx - 4), int(cy + bounce + 3))
        p.drawPoint(int(cx + 4), int(cy + bounce + 3))
        p.drawArc(QRectF(cx - 3, cy + bounce + 3, 6, 4.5), 200 * 16, 140 * 16)
