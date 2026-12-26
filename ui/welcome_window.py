"""First meeting."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from ui import theme
from ui.controls import Card, Segmented, Toggle
from ui.settings_window import STYLE, illustration
from utils.system_utils import resource_path


class WelcomeWindow(QWidget):
    finished = Signal()

    def __init__(self, settings):
        super().__init__(None)
        self.s = settings
        self._done = False
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Hello from Mimi")
        self.setWindowIcon(QIcon(str(resource_path("assets", "icons", "mimi.ico"))))
        self.setFixedSize(560, 610)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(26, 20, 26, 22)
        self.stack = QStackedWidget()
        lay.addWidget(self.stack)
        self.stack.addWidget(self._hello())
        self.stack.addWidget(self._setup())

    def _label(self, text, px, weight, color=theme.INK):
        w = QLabel(text, alignment=Qt.AlignCenter, wordWrap=True)
        w.setFont(theme.font(px, weight))
        w.setStyleSheet(f"color: {color};")
        return w

    def _picture(self, name, size):
        w = QLabel(alignment=Qt.AlignCenter)
        w.setPixmap(illustration(name, size, self.devicePixelRatioF()))
        return w

    def _hello(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(10)
        lay.addStretch()
        lay.addWidget(self._picture("welcome.webp", 290))
        lay.addWidget(self._label("Hello! I'm Mimi! 🐱", 28, QFont.Bold))
        lay.addWidget(self._label("I'm your new little desktop companion.", 16, QFont.DemiBold, "#75648a"))
        lay.addWidget(self._label("I'll keep you company and remind you to drink water!", 15, QFont.Medium, "#75648a"))
        lay.addSpacing(12)
        b = QPushButton("Let's be best friends! ❤️", cursor=Qt.PointingHandCursor)
        b.setProperty("kind", "primary")
        b.setStyleSheet("font-size: 15px; padding: 12px 30px; border-radius: 19px;")
        b.clicked.connect(self._next)
        lay.addWidget(b, 0, Qt.AlignCenter)
        lay.addStretch()
        self.next_button = b
        return w

    def _setup(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setSpacing(4)
        lay.addWidget(self._picture("love.webp", 120))
        lay.addWidget(self._label("Tell me a little about us", 20, QFont.Bold))
        c = Card()
        self.nick = QLineEdit(self.s.get("general.nickname"), maxLength=24, placeholderText="Princess")
        self.cat = QLineEdit(self.s.get("general.cat_name"), maxLength=24)
        for x, n in ((self.nick, "Your nickname"), (self.cat, "Cat name")):
            x.setFixedWidth(190)
            x.setAccessibleName(n)
        self.interval = self.s.get("reminders.interval")
        seg = Segmented([(30, "30"), (45, "45"), (60, "60"), (90, "90")], self.interval, "Reminder interval in minutes")
        seg.picked.connect(lambda v: setattr(self, "interval", v))
        self.sound = Toggle(self.s.get("sound.enabled"), "Soft sounds")
        self.startup = Toggle(self.s.get("system.start_with_windows"), "Start with Windows")
        c.row("What should I call you?", self.nick)
        c.row("My name", self.cat)
        c.row("Water reminder", seg, "Every how many minutes.")
        c.row("Soft sounds", self.sound)
        c.row("Be here when Windows starts", self.startup)
        lay.addWidget(c)
        b = QPushButton("Start our friendship 🐾", cursor=Qt.PointingHandCursor)
        b.setProperty("kind", "primary")
        b.setStyleSheet("font-size: 14px; padding: 11px 28px; border-radius: 17px;")
        b.clicked.connect(self.finish)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(b)
        row.addStretch()
        lay.addLayout(row)
        self.done_button = b
        return w

    def _next(self):
        self.stack.setCurrentIndex(1)
        self.nick.setFocus()

    def finish(self):
        s = self.s
        s.set("general.nickname", self.nick.text())
        s.set("general.cat_name", self.cat.text())
        s.set("reminders.interval", self.interval)
        s.set("sound.enabled", self.sound.isChecked())
        s.set("system.start_with_windows", self.startup.isChecked())
        self._done = True
        self.close()

    def showEvent(self, e):
        super().showEvent(e)
        a = QPropertyAnimation(self, b"windowOpacity", self)
        a.setDuration(320)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.start(QPropertyAnimation.DeleteWhenStopped)

    def closeEvent(self, e):
        e.accept()
        # Closing early keeps the defaults; Mimi still moves in. Startup is only registered when agreed to.
        if not self._done:
            self.s.set("system.start_with_windows", False)
        self.finished.emit()
