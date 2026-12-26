"""Small custom controls used by the settings and welcome windows."""
from __future__ import annotations

from PySide6.QtCore import (Property, QEasingCurve, QEvent, QObject, QPointF, QPropertyAnimation, QRectF, QSize, Qt, Signal)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QButtonGroup, QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from ui import theme


class Toggle(QAbstractButton):
    def __init__(self, checked=False, name="", parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.StrongFocus)
        self._pos = float(checked)
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self.toggled.connect(self._go)

    def _go(self, on):
        self._anim.stop()
        self._anim.setEndValue(float(on))
        self._anim.start()

    def _get(self):
        return self._pos

    def _set(self, v):
        self._pos = v
        self.update()
    knob = Property(float, _get, _set)

    def sizeHint(self):
        return QSize(50, 30)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(2, 2, 46, 26)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#d9cfe2"))
        p.drawRoundedRect(r, 13, 13)
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0, QColor("#ff8fb4"))
        g.setColorAt(1, QColor("#b39bf2"))
        p.setOpacity(self._pos)
        p.setBrush(g)
        p.drawRoundedRect(r, 13, 13)
        p.setOpacity(1)
        x = 15 + 20 * self._pos
        p.setBrush(QColor(90, 60, 110, 40))
        p.drawEllipse(QPointF(x, 16.2), 10.4, 10.4)
        p.setBrush(QColor("white"))
        p.drawEllipse(QPointF(x, 15), 10, 10)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(theme.INK), 1.6))
            p.drawRoundedRect(r.adjusted(-1, -1, 1, 1), 14, 14)


class Segmented(QWidget):
    """A pill row of mutually exclusive choices."""
    picked = Signal(object)

    def __init__(self, options, value, name="", parent=None):
        super().__init__(parent)
        self.setObjectName("seg")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setAccessibleName(name)
        self.setStyleSheet(f"""#seg {{ background: #f6effa; border-radius: 16px; }}
            QPushButton {{ border: 2px solid transparent; background: transparent; border-radius: 13px; padding: 5px 12px; color: #75648a;
                          font: 600 13px "Segoe UI Variable Text","Segoe UI"; }}
            QPushButton:hover {{ color: {theme.PINK_DEEP}; }}
            QPushButton:checked {{ background: white; color: #d64f82; border: 2px solid #ffd3e2; }}
            QPushButton:focus {{ border: 2px solid {theme.LAVENDER}; }}""")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._buttons = {}
        for v, text in options:
            b = QPushButton(text, checkable=True, cursor=Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=v: self.picked.emit(v))
            self._group.addButton(b)
            lay.addWidget(b)
            self._buttons[v] = b
        self.set_value(value)

    def set_value(self, v):
        if v in self._buttons:
            self._buttons[v].setChecked(True)


class _NoWheel(QObject):
    """Scrolling the page must not change a slider by accident."""

    def eventFilter(self, obj, e):
        if e.type() == QEvent.Wheel:
            e.ignore()
            return True
        return False


class Slider(QWidget):
    changed = Signal(int)

    def __init__(self, lo, hi, value, step=1, suffix="", name="", parent=None):
        super().__init__(parent)
        self.step, self.suffix = step, suffix
        self.s = QSlider(Qt.Horizontal, minimum=lo // step, maximum=hi // step, value=round(value / step))
        self.s.setFixedWidth(170)
        self.s.setAccessibleName(name)
        self.s.setCursor(Qt.PointingHandCursor)
        self._f = _NoWheel(self)
        self.s.installEventFilter(self._f)
        self.s.setStyleSheet(f"""QSlider {{ height: 26px; }}
            QSlider::groove:horizontal {{ height: 6px; border-radius: 3px; background: #eee4f4; }}
            QSlider::sub-page:horizontal {{ border-radius: 3px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ff9dbd, stop:1 #b9a6f2); }}
            QSlider::handle:horizontal {{ width: 18px; height: 18px; margin: -7px 0; border-radius: 10px; background: white; border: 2px solid #f58db0; }}
            QSlider::handle:horizontal:focus {{ border-color: #7b5fd0; }}""")
        self.lab = QLabel()
        self.lab.setFixedWidth(46)
        self.lab.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.lab.setStyleSheet(f"color: {theme.SOFT}; font: 600 12px 'Segoe UI';")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.s)
        lay.addWidget(self.lab)
        self.s.valueChanged.connect(self._moved)
        self._text()

    def _text(self):
        self.lab.setText(f"{self.s.value() * self.step}{self.suffix}")

    def _moved(self, v):
        self._text()
        self.changed.emit(v * self.step)

    def set_value(self, v):
        self.s.blockSignals(True)
        self.s.setValue(round(v / self.step))
        self.s.blockSignals(False)
        self._text()


class Card(QFrame):
    def __init__(self, title=None, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(24, 18, 24, 22)
        self.lay.setSpacing(4)
        if title:
            t = QLabel(title)
            t.setIndent(0)
            t.setFont(theme.font(15, QFont.Bold))
            t.setStyleSheet(f"color: {theme.INK}; padding-bottom: 4px;")
            self.lay.addWidget(t)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        theme.soft_card(p, QRectF(self.rect()).adjusted(7, 4, -7, -10), 20, shadow=6)

    def row(self, title, control, hint=None):
        w = QWidget()
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 7, 0, 7)
        lay.setSpacing(18)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        a = QLabel(title)
        a.setFont(theme.font(14, QFont.DemiBold))
        a.setStyleSheet(f"color: {theme.INK};")
        texts.addWidget(a)
        if hint:
            b = QLabel(hint, wordWrap=True)
            b.setFont(theme.font(12))
            b.setStyleSheet("color: #7d6c8f;")
            texts.addWidget(b)
        lay.addLayout(texts, 1)
        if control is not None:
            lay.addWidget(control, 0, Qt.AlignRight | Qt.AlignVCenter)
        self.lay.addWidget(w)
        return w
