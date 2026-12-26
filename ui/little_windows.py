"""The small windows of version 1.1: letters, photos, to-dos, mood, breathing, games and Mimi's home."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QImageReader, QLinearGradient, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from core.companionship import MOODS
from ui import theme
from utils import screen_utils
from utils.system_utils import resource_path

FLOAT = Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint | Qt.WindowStaysOnTopHint
QUIET = FLOAT | Qt.WindowDoesNotAcceptFocus


def beside(w: QWidget, cat):
    """Place a window next to the cat, on the roomier side, fully on screen."""
    area = screen_utils.screen_area(cat.feet)
    gap = int(cat.size_px * .45)
    x = cat.feet.x() - gap - w.width() if cat.feet.x() > area.center().x() else cat.feet.x() + gap
    y = cat.feet.y() - w.height()
    w.move(max(area.left(), min(area.right() - w.width(), x)), max(area.top(), min(area.bottom() - w.height(), y)))


def label(text="", px=14, weight=QFont.Medium, color=theme.INK, wrap=False, center=False):
    w = QLabel(text, wordWrap=wrap)
    w.setTextFormat(Qt.PlainText)
    w.setFont(theme.font(px, weight))
    w.setStyleSheet(f"color: {color};")
    if center:
        w.setAlignment(Qt.AlignCenter)
    return w


class CardWindow(QWidget):
    """Floating pastel card that can be dragged by its background and closed with Esc."""
    M = 12

    def __init__(self, title, width):
        super().__init__(None)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowFlags(FLOAT)
        self.setWindowTitle(title)
        self.setFixedWidth(width)
        self.fill = QColor("white")
        self.setStyleSheet(theme.BUTTONS + f"""
            QLineEdit {{ background: #fdfaff; border: 1.5px solid #e9ddf2; border-radius: 12px; padding: 7px 11px; color: {theme.INK};
                font: 13px "Segoe UI Variable Text","Segoe UI","Segoe UI Emoji"; }}
            QLineEdit:focus {{ border-color: {theme.LAVENDER}; }}
            QScrollArea, #inner {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: transparent; width: 8px; }}
            QScrollBar::handle:vertical {{ background: #dccbe8; border-radius: 4px; min-height: 30px; }}
            QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: transparent; }}""")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(self.M + 22, self.M + 14, self.M + 22, self.M + 20)
        self.lay.setSpacing(9)
        head = QHBoxLayout()
        self.title = label(title, 17, QFont.Bold)
        close = QPushButton("✕")
        close.setProperty("kind", "quiet")
        close.setAccessibleName("Close")
        close.setCursor(Qt.PointingHandCursor)
        close.setFocusPolicy(Qt.TabFocus)
        close.clicked.connect(self.hide)
        head.addWidget(self.title, 1)
        head.addWidget(close)
        self.lay.addLayout(head)
        self._grab = None

    def button(self, text, fn, kind=None):
        b = QPushButton(text, cursor=Qt.PointingHandCursor)
        if kind:
            b.setProperty("kind", kind)
        b.clicked.connect(lambda *_: fn())
        return b

    def open_by(self, cat):
        self.adjustSize()
        beside(self, cat)
        self.show()
        self.raise_()
        self.activateWindow()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = self.M
        theme.soft_card(p, QRectF(self.rect()).adjusted(m, m - 2, -m, -m - 2), 22, self.fill, 9)

    def mousePressEvent(self, e):
        self._grab = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._grab and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._grab)

    def mouseReleaseEvent(self, _):
        self._grab = None

    def keyPressEvent(self, e):
        self.hide() if e.key() == Qt.Key_Escape else super().keyPressEvent(e)


class LetterWindow(CardWindow):
    """Pick an envelope, read the letter."""
    opened = Signal(str)

    def __init__(self):
        super().__init__("Open when...", 420)
        self.stack = QStackedWidget()
        self.lay.addWidget(self.stack)
        self.picker, self.inner = QScrollArea(widgetResizable=True), None
        self.stack.addWidget(self.picker)
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        self.area = QScrollArea(widgetResizable=True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.text = label("", 15, QFont.Medium, wrap=True)
        self.text.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.text.setMargin(6)
        self.area.setWidget(self.text)
        self.area.viewport().setAutoFillBackground(False)
        self.text.setObjectName("inner")
        v.addWidget(self.area, 1)
        self.sign = label("", 15, QFont.Bold, theme.PINK_DEEP)
        self.sign.setAlignment(Qt.AlignRight)
        v.addWidget(self.sign)
        v.addWidget(self.button("Back to the envelopes", self._back), 0, Qt.AlignLeft)
        self.stack.addWidget(page)
        self.setFixedHeight(430)

    def show_all(self, envelopes, seen, signature, cat):
        self.sign.setText(f"With love, {signature} ♥" if signature else "With love ♥")
        self.inner = QWidget(objectName="inner")
        v = QVBoxLayout(self.inner)
        v.setContentsMargins(0, 0, 6, 0)
        v.setSpacing(8)
        self.buttons = []
        for e in envelopes:
            b = self.button(f"{'💌' if e['title'] not in seen else '💗'}   {e['title']}", lambda e=e: self.read(e))
            b.setStyleSheet("text-align: left; padding: 13px 16px; border-radius: 16px;")
            v.addWidget(b)
            self.buttons.append(b)
        v.addStretch()
        self.picker.setWidget(self.inner)
        self.picker.viewport().setAutoFillBackground(False)
        self._back()
        self.open_by(cat)

    def _back(self):
        self.title.setText("Open when...")
        self.fill = QColor("white")
        self.stack.setCurrentIndex(0)
        self.update()

    def read(self, e):
        self.title.setText(f"Open when {e['title']}")
        self.text.setText(e["text"])
        self.fill = QColor("#fffaf3")
        self.area.verticalScrollBar().setValue(0)
        self.stack.setCurrentIndex(1)
        self.update()
        self.opened.emit(e["title"])


class PhotoCard(QWidget):
    """A polaroid that Mimi holds up for a little while. Click to put it away."""

    def __init__(self):
        super().__init__(None)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowFlags(QUIET)
        self.setWindowTitle("A memory")
        self.setCursor(Qt.PointingHandCursor)
        self.pm, self.caption = QPixmap(), ""
        self._t = QTimer(self, singleShot=True)
        self._t.timeout.connect(self.hide)

    def show_photo(self, path, caption, cat, seconds=15):
        r = QImageReader(str(path))
        r.setAutoTransform(True)
        img = r.read()
        if img.isNull():
            return False
        d = self.devicePixelRatioF()
        self.pm = QPixmap.fromImage(img.scaled(int(230 * d), int(230 * d), Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.pm.setDevicePixelRatio(d)
        self.caption = caption
        s = self.pm.deviceIndependentSize()
        self.card = QRectF(0, 0, s.width() + 24, s.height() + 56)
        self.setFixedSize(int(self.card.width() + 50), int(self.card.height() + 50))
        beside(self, cat)
        self.show()
        self._t.start(int(seconds * 1000))
        return True

    def mousePressEvent(self, _):
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.translate(self.width() / 2, self.height() / 2)
        p.rotate(-3)
        c = self.card.translated(-self.card.width() / 2, -self.card.height() / 2)
        theme.soft_card(p, c, 8)
        p.drawPixmap(c.topLeft() + QPointF(12, 12), self.pm)
        p.setPen(QColor(theme.INK))
        f = theme.font(14, QFont.DemiBold)
        f.setItalic(True)
        p.setFont(f)
        r = QRectF(c.left() + 10, c.bottom() - 42, c.width() - 20, 38)
        p.drawText(r, Qt.AlignCenter, p.fontMetrics().elidedText(self.caption or "♥", Qt.ElideRight, int(r.width())))


class TodoNote(CardWindow):
    """A sticky note with a tiny to-do list."""
    LIMIT = 12

    def __init__(self, store):
        super().__init__("To-do 📝", 290)
        self.store = store
        self.fill = QColor("#fff9dc")
        self.rows = QVBoxLayout()
        self.rows.setSpacing(3)
        self.lay.addLayout(self.rows)
        self.entry = QLineEdit(placeholderText="Add something...", maxLength=80)
        self.entry.setAccessibleName("New to-do")
        self.entry.returnPressed.connect(self._add)
        self.lay.addWidget(self.entry)
        self.clear = self.button("Clear finished", self._clear, "quiet")
        self.lay.addWidget(self.clear, 0, Qt.AlignRight)
        self._fill()

    def open_by(self, cat):
        self._fill()
        super().open_by(cat)

    def items(self):
        return [{"text": x["text"], "done": x.get("done") is True} for x in self.store.get("todos", [], list)
                if isinstance(x, dict) and isinstance(x.get("text"), str)][:self.LIMIT]

    def _save(self, items):
        self.store.update(todos=items)
        QTimer.singleShot(0, self._fill)

    def _add(self):
        t = " ".join(self.entry.text().split())
        items = self.items()
        if t and len(items) < self.LIMIT:
            self.entry.clear()
            self._save(items + [{"text": t, "done": False}])

    def _check(self, i, on):
        items = self.items()
        items[i]["done"] = on
        self._save(items)

    def _clear(self):
        self._save([x for x in self.items() if not x["done"]])

    def _fill(self):
        while self.rows.count():
            w = self.rows.takeAt(0).widget()
            w.hide()
            w.deleteLater()
        items = self.items()
        for i, x in enumerate(items):
            c = QCheckBox(x["text"])
            f = theme.font(14, QFont.DemiBold)
            f.setStrikeOut(x["done"])
            c.setFont(f)
            c.setStyleSheet(f"""QCheckBox {{ color: {'#a598ae' if x['done'] else theme.INK}; spacing: 9px; padding: 3px 0; }}
                QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 6px; border: 2px solid #f58db0; background: white; }}
                QCheckBox::indicator:checked {{ background: #ff8fb4; }}""")
            c.setChecked(x["done"])
            c.toggled.connect(lambda on, i=i: self._check(i, on))
            self.rows.addWidget(c)
        self.clear.setVisible(any(x["done"] for x in items))
        self.entry.setVisible(len(items) < self.LIMIT)
        QTimer.singleShot(0, self.adjustSize)


class MoodCard(CardWindow):
    picked = Signal(str)

    def __init__(self, store):
        super().__init__("How are you feeling?", 400)
        self.store = store
        row = QHBoxLayout()
        row.setSpacing(6)
        for key, face, name in MOODS:
            b = self.button(f"{face}\n{name}", lambda k=key: self._pick(k))
            b.setStyleSheet("padding: 9px 4px; font-size: 14px; border-radius: 15px;")
            row.addWidget(b, 1)
        self.lay.addLayout(row)
        self.week = label("", 13, QFont.Medium, "#7d6c8f", wrap=True)
        self.lay.addWidget(self.week)
        self.lay.addWidget(label("Only kept on this computer.", 12, QFont.Medium, "#7d6c8f"))

    def open_by(self, cat):
        faces = {k: f for k, f, _ in MOODS}
        log = [faces[x[1]] for x in self.store.get("moods", [], list)[-7:] if isinstance(x, list) and len(x) == 2 and x[1] in faces]
        self.week.setText("Lately:  " + "  ".join(log))
        self.week.setVisible(bool(log))
        super().open_by(cat)

    def _pick(self, key):
        self.hide()
        self.picked.emit(key)


class BreathCircle(QWidget):
    """Four seconds in, four seconds out, in step with Mimi's own breathing."""
    finished = Signal(bool)
    CYCLES = 7

    def __init__(self):
        super().__init__(None)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowFlags(QUIET)
        self.setWindowTitle("Breathe with Mimi")
        self.setFixedSize(230, 230)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Click to stop")
        self._t = QTimer(self, interval=33)
        self._t.timeout.connect(self._tick)
        self._t0 = 0.0

    def start(self, cat):
        top = cat.top_center()
        a = screen_utils.screen_area(cat.feet)
        x, y = top.x() - self.width() // 2, top.y() - self.height() - 4
        if y < a.top():
            beside(self, cat)
        else:
            self.move(max(a.left(), min(a.right() - self.width(), x)), y)
        self._t0 = time.perf_counter()
        self.show()
        self._t.start()

    def _tick(self):
        if time.perf_counter() - self._t0 > self.CYCLES * 8:
            return self._end(True)
        self.update()

    def _end(self, whole):
        self._t.stop()
        self.hide()
        self.finished.emit(whole)

    def mousePressEvent(self, _):
        self._end(False)

    def paintEvent(self, _):
        t = (time.perf_counter() - self._t0) / 8
        k = (1 - math.cos(2 * math.pi * t)) / 2
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(115, 115)
        p.setPen(Qt.NoPen)
        for i, a in ((1.0, 60), (.86, 90)):
            p.setBrush(QColor(190, 170, 248, a))
            p.drawEllipse(c, (52 + 56 * k) * i, (52 + 56 * k) * i)
        g = QRadialGradient(c, 70)
        g.setColorAt(0, QColor("#ffffff"))
        g.setColorAt(1, QColor("#ffe3ee"))
        p.setBrush(g)
        p.drawEllipse(c, 46 + 26 * k, 46 + 26 * k)
        p.setPen(QColor(theme.INK))
        p.setFont(theme.font(16, QFont.Bold))
        p.drawText(QRectF(0, 88, 230, 30), Qt.AlignCenter, "Breathe in" if t % 1 < .5 else "Breathe out")
        p.setFont(theme.font(12))
        p.drawText(QRectF(0, 114, 230, 22), Qt.AlignCenter, f"{max(1, self.CYCLES - int(t))} left")


class Laser(QWidget):
    """A click-through red dot that rides on the mouse pointer."""

    def __init__(self):
        super().__init__(None)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowFlags(QUIET | Qt.WindowTransparentForInput)
        self.setWindowTitle("Laser")
        self.setFixedSize(44, 44)
        self._t = QTimer(self, interval=20)
        self._t.timeout.connect(self._follow)

    def _follow(self):
        self.move(QCursor.pos() - QPoint(22, 22))

    def showEvent(self, e):
        self._follow()
        self._t.start()
        super().showEvent(e)

    def hideEvent(self, e):
        self._t.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        g = QRadialGradient(QPointF(22, 22), 20)
        for at, c in ((0, QColor(255, 235, 235)), (.18, QColor(255, 60, 80)), (.4, QColor(255, 60, 80, 110)), (1, QColor(255, 60, 80, 0))):
            g.setColorAt(at, c)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawEllipse(QPointF(22, 22), 20, 20)


class YarnBall(QWidget):
    """Grab it, fling it: bounces along the ground Mimi stands on."""
    thrown = Signal()

    def __init__(self):
        super().__init__(None)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowFlags(QUIET)
        self.setWindowTitle("Yarn")
        self.setCursor(Qt.OpenHandCursor)
        self.src = QPixmap(str(resource_path("assets", "home", "yarn.webp")))
        self.x = self.y = self.vx = self.vy = self.rot = 0.0
        self.held = False
        self._trail = []
        self._t = QTimer(self, interval=16)
        self._t.timeout.connect(self._tick)

    def place(self, x, ground, size, area: QRect):
        self.d = max(26, int(size * .15))
        self.setFixedSize(self.d + 4, self.d + 4)
        self.ground, self.area = ground - self.d / 2, area
        self.x, self.y, self.vx, self.vy = float(x), self.ground - 40, 0.0, 0.0
        self.held = False
        self._sync()
        self.show()
        self._last = time.perf_counter()
        self._t.start()

    def throw(self, vx, vy):
        self.vx, self.vy = max(-1500, min(1500, vx)), max(-1300, min(600, vy))
        self.held = False
        self.thrown.emit()

    def moving(self):
        return self.held or abs(self.vx) > 25 or abs(self.vy) > 40 or self.ground - self.y > 3

    def _sync(self):
        self.move(round(self.x - self.width() / 2), round(self.y - self.height() / 2))
        self.update()

    def _tick(self):
        now = time.perf_counter()
        dt, self._last = min(.04, now - self._last), now
        if self.held:
            return
        self.vy += 2200 * dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.rot += self.vx * dt * 114 / self.d
        if self.y >= self.ground:
            self.y = self.ground
            self.vy = -self.vy * .48 if self.vy > 130 else 0
            self.vx *= math.exp(-1.7 * dt)
        lo, hi = self.area.left() + self.d / 2, self.area.right() - self.d / 2
        if not lo <= self.x <= hi:
            self.x = max(lo, min(hi, self.x))
            self.vx *= -.55
        if self.y < self.area.top() + self.d / 2:
            self.y, self.vy = self.area.top() + self.d / 2, abs(self.vy) * .3
        self._sync()

    def hideEvent(self, e):
        self._t.stop()
        super().hideEvent(e)

    def mousePressEvent(self, e):
        self.held, self._trail = True, []
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self.held:
            q = e.globalPosition()
            self.x, self.y = q.x(), min(self.ground, q.y())
            self._trail = [t for t in self._trail if time.perf_counter() - t[0] < .1] + [(time.perf_counter(), q.x(), q.y())]
            self._sync()

    def mouseReleaseEvent(self, _):
        self.setCursor(Qt.OpenHandCursor)
        t = self._trail
        dt = t[-1][0] - t[0][0] if len(t) > 1 else 0
        self.throw((t[-1][1] - t[0][1]) / dt, (t[-1][2] - t[0][2]) / dt) if dt > .005 else self.throw(0, 0)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.translate(self.width() / 2, self.height() / 2)
        p.rotate(self.rot)
        r = self.d / 2
        p.drawPixmap(QRectF(-r, -r, self.d, self.d), self.src, QRectF(self.src.rect()))


class HomeCorner(QWidget):
    """Cushion, scratching post and diyas. Sits behind the cat and lets every click through."""

    def __init__(self):
        super().__init__(None)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("Mimi's corner")
        self.on_top = None
        self.pics = {n: QPixmap(str(resource_path("assets", "home", f"{n}.webp"))) for n in ("cushion", "post", "diya")}
        self.items, self.size, self.side = (), 190, -1

    def arrange(self, items, feet, size, side, on_top, opacity):
        """side: -1 puts the post on her left, 1 on her right."""
        if self.on_top != on_top:
            self.on_top = on_top
            self.setWindowFlags((QUIET if on_top else QUIET & ~Qt.WindowStaysOnTopHint) | Qt.WindowTransparentForInput)
        self.items, self.size, self.side = tuple(items), size, side
        self.setFixedSize(int(size * 2.1), int(size * .74))
        self.move(feet.x() - self.width() // 2, feet.y() - int(size * .64))
        self.setWindowOpacity(opacity)
        self.setVisible(bool(items))
        self.update()

    def _put(self, p, name, cx, bottom, width):
        pm = self.pics[name]
        h = width * pm.height() / pm.width()
        p.drawPixmap(QRectF(cx - width / 2, bottom - h, width, h), pm, QRectF(pm.rect()))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        s, mid, ground = self.size, self.width() / 2, self.size * .64
        if "post" in self.items:
            self._put(p, "post", mid + self.side * s * .72, ground + s * .02, s * .27)
        if "cushion" in self.items:
            self._put(p, "cushion", mid, ground + s * .075, s * .84)
        if "diya" in self.items:
            for x in (-.5, .5):
                self._put(p, "diya", mid + x * s, ground + s * .09, s * .2)
