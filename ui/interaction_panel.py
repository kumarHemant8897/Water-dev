"""The little card that opens on double click: status and things to do together."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui import theme
from utils import screen_utils
from utils.animation_utils import drop_path


class Bond(QWidget):
    """Friendship level with a small progress bar."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(34)
        self.title, self.level, self.k = "", 1, 0.0

    def set(self, title, level, k):
        self.title, self.level, self.k = title, level, k
        self.setAccessibleName(f"Friendship level {level}, {title}")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QColor("#7d6c8f"))
        p.setFont(theme.font(12))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignLeft | Qt.AlignVCenter, f"Friendship level {self.level}")
        p.setPen(QColor(theme.INK))
        p.setFont(theme.font(13, QFont.DemiBold))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignRight | Qt.AlignVCenter, self.title)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f1e7f6"))
        p.drawRoundedRect(QRectF(0, 23, self.width(), 8), 4, 4)
        g = QLinearGradient(0, 0, self.width(), 0)
        g.setColorAt(0, QColor("#ff9dbd"))
        g.setColorAt(1, QColor("#b9a6f2"))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(0, 23, max(8, self.width() * self.k), 8), 4, 4)


class Week(QWidget):
    """Seven little drops, fuller on days with more check-ins. No goals, no judgement."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(44)
        self.days = []

    def set(self, days):
        self.days = days
        self.setAccessibleName("Water check-ins this week: " + ", ".join(str(n) for _, n in days))
        self.setToolTip("  ".join(f"{d} {n}" for d, n in days))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w = self.width() / 7
        for i, (d, n) in enumerate(self.days):
            x = w * (i + .5)
            path = drop_path(x, 15, 9)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#e8eef7"))
            p.drawPath(path)
            if n:
                p.save()
                p.setClipPath(path)
                p.setBrush(QColor("#6fbff2"))
                h = 25 * min(1, .25 + n * .125)
                p.drawRect(QRectF(x - 10, 27 - h, 20, h))
                p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor("#4a9fdc" if n else "#c3d0e0"), 1.3))
            p.drawPath(path)
            p.setPen(QColor(theme.INK if i == 6 else "#7d6c8f"))
            p.setFont(theme.font(11, QFont.Bold if i == 6 else QFont.Medium))
            p.drawText(QRectF(x - w / 2, 29, w, 15), Qt.AlignCenter, d)


class InteractionPanel(QWidget):
    M = 12

    def __init__(self, app):
        super().__init__(None)
        self.app = app
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Tool | Qt.NoDropShadowWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("Mimi")
        self.setStyleSheet(theme.BUTTONS + "QPushButton { padding: 9px 10px; text-align: left; border-radius: 13px; }")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(self.M + 20, self.M + 14, self.M + 20, self.M + 18)
        lay.setSpacing(7)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setFont(theme.font(18, QFont.Bold))
        self.title.setStyleSheet(f"color: {theme.INK};")
        close = QPushButton("✕")
        close.setProperty("kind", "quiet")
        close.setAccessibleName("Close")
        close.setCursor(Qt.PointingHandCursor)
        close.clicked.connect(self.hide)
        head.addWidget(self.title, 1)
        head.addWidget(close)
        lay.addLayout(head)
        self.stats = QWidget()
        g = QGridLayout(self.stats)
        g.setContentsMargins(0, 0, 0, 6)
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(5)
        self.values = {}
        for i, (k, text) in enumerate((("mood", "Mood"), ("last", "Last time together"), ("next", "Next water reminder"),
                                       ("count", "Today's water check-ins"))):
            a, b = QLabel(text), QLabel()
            a.setFont(theme.font(12))
            a.setStyleSheet("color: #7d6c8f;")
            b.setFont(theme.font(13, QFont.DemiBold))
            b.setStyleSheet(f"color: {theme.INK};")
            g.addWidget(a, i, 0)
            g.addWidget(b, i, 1, Qt.AlignRight)
            self.values[k] = b
        lay.addWidget(self.stats)
        self.bond = Bond()
        lay.addWidget(self.bond)
        self.week = Week()
        lay.addWidget(self.week)
        self.count = QLabel()
        self.count.setTextFormat(Qt.PlainText)
        self.count.setWordWrap(True)
        self.count.setFont(theme.font(13, QFont.DemiBold))
        self.count.setStyleSheet("color: #c9477a;")
        lay.addWidget(self.count)
        grid = QGridLayout()
        grid.setSpacing(8)
        self.actions = {}
        for i, (key, text) in enumerate((("pet", "💗  Pet"), ("treat", "🐟  Give a treat"), ("play", "🧶  Play"),
                                         ("water", "💧  Give water"), ("sleep", "💤  Sleep"), ("wake", "☀️  Wake up"),
                                         ("yarn", "🎾  Throw yarn"), ("laser", "🔴  Laser"), ("fortune", "🥠  Fortune"),
                                         ("breathe", "🌸  Breathe"), ("mood", "😊  My mood"), ("todo", "📝  To-do"),
                                         ("letters", "💌  Open when..."), ("note", "💗  Love note"))):
            b = QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(126)
            b.clicked.connect(lambda _=False, k=key: self._do(k))
            grid.addWidget(b, i // 3, i % 3)
            self.actions[key] = b
        lay.addLayout(grid)
        self._timer = QTimer(self, interval=5000)
        self._timer.timeout.connect(self.refresh)

    def _do(self, key):
        i, x, cat = self.app.interactions, self.app.extras, self.app.cat
        if key in ("yarn", "laser", "breathe", "mood", "todo", "letters"):
            self.hide()
        {"yarn": x.throw_yarn, "laser": x.play_laser, "fortune": x.fortune, "breathe": x.breathe, "mood": lambda: x.mood.open_by(cat),
         "todo": lambda: x.todo.open_by(cat), "letters": x.open_letters, "note": x.love_note, "pet": i.pet, "treat": i.treat, "play": i.play, "water": i.give_water, "sleep": i.sleep, "wake": i.wake}[key]()
        self.refresh()

    def refresh(self):
        a = self.app
        self.title.setText(f"{a.settings.get('general.cat_name')} 🐱")
        self.stats.setVisible(a.settings.get("general.show_panel_stats"))
        self.values["mood"].setText(a.pet.mood())
        self.values["last"].setText(a.pet.last_interaction())
        self.values["next"].setText(a.reminders.status_text())
        self.values["count"].setText(str(a.reminders.count_today()))
        self.actions["sleep"].setEnabled(not a.pet.asleep)
        self.actions["wake"].setEnabled(a.pet.asleep)
        x, stats = a.extras, a.settings.get("general.show_panel_stats")
        self.bond.set(x.friendship.title(), x.friendship.level, x.friendship.progress())
        self.week.set(a.reminders.week())
        self.bond.setVisible(stats)
        self.week.setVisible(stats and any(n for _, n in self.week.days))
        self.count.setText(x.countdown_text())
        self.count.setVisible(bool(self.count.text()))
        self.actions["letters"].setVisible(bool(x.keepsakes.all("envelopes")))
        self.actions["note"].setVisible(bool(x.keepsakes.all("notes")))
        self.layout().activate()
        self.adjustSize()

    def open_near(self, cat):
        self.refresh()
        area = screen_utils.screen_area(cat.feet)
        gap = int(cat.size_px * .42)
        x = cat.feet.x() - gap - self.width()
        if x < area.left():
            x = cat.feet.x() + gap
        y = cat.feet.y() - self.height() + 6
        self.move(QPoint(max(area.left(), min(area.right() - self.width(), x)),
                         max(area.top(), min(area.bottom() - self.height(), y))))
        self.show()
        self.raise_()
        self.activateWindow()
        self._timer.start()

    def hideEvent(self, e):
        self._timer.stop()
        super().hideEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(e)

    def event(self, e):
        if e.type() == QEvent.WindowDeactivate:
            self.hide()  # click anywhere else to close
        return super().event(e)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        m = self.M
        theme.soft_card(p, QRectF(self.rect()).adjusted(m, m - 2, -m, -m - 2), 22, shadow=9)
