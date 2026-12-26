"""The little card that opens on double click: status and things to do together."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QFont, QPainter
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui import theme
from utils import screen_utils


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
        grid = QGridLayout()
        grid.setSpacing(8)
        self.actions = {}
        for i, (key, text) in enumerate((("pet", "💗  Pet"), ("treat", "🐟  Give a treat"), ("play", "🧶  Play"),
                                         ("water", "💧  Give water"), ("sleep", "💤  Sleep"), ("wake", "☀️  Wake up"))):
            b = QPushButton(text)
            b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(132)
            b.clicked.connect(lambda _=False, k=key: self._do(k))
            grid.addWidget(b, i // 2, i % 2)
            self.actions[key] = b
        lay.addLayout(grid)
        self._timer = QTimer(self, interval=5000)
        self._timer.timeout.connect(self.refresh)

    def _do(self, key):
        i = self.app.interactions
        {"pet": i.pet, "treat": i.treat, "play": i.play, "water": i.give_water, "sleep": i.sleep, "wake": i.wake}[key]()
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
