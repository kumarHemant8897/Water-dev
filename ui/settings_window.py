"""Settings. Every change applies immediately and is saved automatically."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTime, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont, QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QStackedWidget, QTimeEdit, QVBoxLayout, QWidget)

from core.reminder_manager import DEFAULT_MESSAGES
from ui import theme
from ui.controls import Card, Segmented, Slider, Toggle
from ui.settings_extra import ExtraPages
from utils.system_utils import RELEASES_URL, VERSION, resource_path

STYLE = theme.BUTTONS + f"""
#root {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #fff3f8, stop:.55 #f6f1ff, stop:1 #ebf6ff); }}
QScrollArea, #page {{ background: transparent; border: none; }}
#nav QPushButton {{ text-align: left; border: 2px solid transparent; background: transparent; padding: 8px 16px; border-radius: 16px;
    font: 600 14px "Segoe UI Variable Text","Segoe UI"; color: #75648a; }}
#nav QPushButton:hover {{ background: rgba(255,255,255,150); }}
#nav QPushButton:checked {{ background: white; color: #d64f82; }}
#nav QPushButton:focus {{ border: 2px solid {theme.LAVENDER}; }}
QLineEdit, QPlainTextEdit, QTimeEdit {{ background: #fdfaff; border: 1.5px solid #e9ddf2; border-radius: 13px; padding: 7px 12px; color: {theme.INK};
    font: 13px "Segoe UI Variable Text","Segoe UI","Segoe UI Emoji"; selection-background-color: #ffc6da; selection-color: {theme.INK}; }}
QLineEdit:focus, QPlainTextEdit:focus, QTimeEdit:focus {{ border-color: {theme.LAVENDER}; }}
QTimeEdit::up-button, QTimeEdit::down-button {{ width: 0; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #dccbe8; border-radius: 3px; min-height: 40px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: transparent; }}
"""


def illustration(name, size, dpr):
    pm = QPixmap(str(resource_path("assets", "illustrations", name)))
    pm = pm.scaled(int(size * dpr), int(size * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pm.setDevicePixelRatio(dpr)
    return pm


class SettingsWindow(ExtraPages, QWidget):
    def __init__(self, app):
        super().__init__(None)
        self.app, self.s = app, app.settings
        self._sync = {}  # settings key -> function that refreshes its control
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setWindowTitle("Mimi settings")
        self.setWindowIcon(QIcon(str(resource_path("assets", "icons", "mimi.ico"))))
        self.setStyleSheet(STYLE)
        self.setFocusPolicy(Qt.ClickFocus)
        self.setMinimumSize(740, 560)
        area = self.screen().availableGeometry()
        self.resize(min(900, area.width() - 40), min(680, area.height() - 60))

        root = QHBoxLayout(self)
        root.setContentsMargins(18, 18, 10, 14)
        root.setSpacing(12)
        nav = QWidget(objectName="nav")
        nav.setFixedWidth(196)
        n = QVBoxLayout(nav)
        n.setContentsMargins(0, 0, 0, 0)
        n.setSpacing(4)
        pic = QLabel(alignment=Qt.AlignCenter)
        pic.setPixmap(illustration("love.webp", 116, self.devicePixelRatioF()))
        n.addWidget(pic)
        self.name_label = QLabel(alignment=Qt.AlignCenter)
        self.name_label.setFont(theme.font(18, QFont.Bold))
        self.name_label.setStyleSheet(f"color: {theme.INK}; padding-bottom: 10px;")
        n.addWidget(self.name_label)
        self.stack = QStackedWidget()
        group = QButtonGroup(self)
        self.nav = []
        for i, (text, build) in enumerate((("🐱   General", self._general), ("💧   Reminders", self._reminders),
                                           ("⏰   Helpers", self._helpers), ("💌   Love notes", self._love),
                                           ("🎀   Dress up", self._dress_up), ("🐾   Animations", self._animations), ("🔔   Sound and quiet", self._sound),
                                           ("⚙️   System", self._system))):
            b = QPushButton(text, checkable=True, cursor=Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda _=False, i=i: self.go(i))
            group.addButton(b)
            n.addWidget(b)
            self.nav.append(b)
            self.stack.addWidget(self._page(build))
        n.addStretch()
        foot = QLabel(f"Changes save by themselves\nMimi {VERSION}", alignment=Qt.AlignCenter)
        foot.setFont(theme.font(11))
        foot.setStyleSheet("color: #8a7a9b;")
        n.addWidget(foot)
        root.addWidget(nav)
        root.addWidget(self.stack, 1)
        self.nav[0].setChecked(True)
        self.s.changed.connect(self._external)
        self._external("general.cat_name", self.s.get("general.cat_name"))

    # -- plumbing ---------------------------------------------------------
    def _page(self, build):
        w = QWidget(objectName="page")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(6)
        build(lay)
        lay.addStretch()
        area = QScrollArea(widgetResizable=True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setWidget(w)
        area.viewport().setAutoFillBackground(False)
        return area

    def go(self, i):
        self.nav[i].setChecked(True)
        if self.stack.currentIndex() == i:
            return
        self.stack.setCurrentIndex(i)
        page = self.stack.currentWidget()
        fx = QGraphicsOpacityEffect(page)
        page.setGraphicsEffect(fx)
        a = QPropertyAnimation(fx, b"opacity", page)
        a.setDuration(170)
        a.setStartValue(.2)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.finished.connect(lambda: page.setGraphicsEffect(None))
        a.start(QPropertyAnimation.DeleteWhenStopped)

    def _external(self, key, value):
        if key in self._sync:
            self._sync[key](value)
        if key == "general.cat_name":
            self.name_label.setText(value)

    def _toggle(self, key, name):
        t = Toggle(self.s.get(key), name)
        t.toggled.connect(lambda v: self.s.set(key, v))
        self._sync[key] = t.setChecked
        return t

    def _slider(self, key, lo, hi, step, suffix, name):
        w = Slider(lo, hi, self.s.get(key), step, suffix, name)
        w.changed.connect(lambda v: self.s.set(key, v))
        self._sync[key] = w.set_value
        return w

    def _segments(self, key, options, name):
        w = Segmented(options, self.s.get(key), name)
        w.picked.connect(lambda v: self.s.set(key, v))
        self._sync[key] = w.set_value
        return w

    def _text(self, key, name, placeholder=""):
        w = QLineEdit(self.s.get(key), maxLength=24, placeholderText=placeholder)
        w.setFixedWidth(200)
        w.setAccessibleName(name)
        w.textEdited.connect(lambda v: self.s.set(key, v))
        w.editingFinished.connect(lambda: w.setText(self.s.get(key)))
        self._sync[key] = lambda v: None if w.hasFocus() else w.setText(v)
        return w

    def _button(self, text, fn, kind=None):
        b = QPushButton(text, cursor=Qt.PointingHandCursor)
        if kind:
            b.setProperty("kind", kind)
        b.clicked.connect(fn)
        return b

    # -- pages ------------------------------------------------------------
    def _general(self, lay):
        c = Card("Names")
        c.row("Cat name", self._text("general.cat_name", "Cat name", "Mimi"))
        c.row("Your nickname", self._text("general.nickname", "Your nickname", "Princess"), "Used in some of the messages.")
        lay.addWidget(c)
        c = Card("On your desktop")
        c.row("Show the cat", self._toggle("general.cat_enabled", "Show the cat"))
        c.row("Size", self._slider("general.cat_size", 110, 320, 10, " px", "Cat size"))
        c.row("Opacity", self._slider("general.opacity", 30, 100, 5, "%", "Cat opacity"))
        c.row("Always on top", self._toggle("general.always_on_top", "Always on top"), "Stay visible above other windows.")
        c.row("Remember position", self._toggle("general.remember_position", "Remember position"))
        c.row("Status in the double-click card", self._toggle("general.show_panel_stats", "Show status"),
              "Mood, next reminder and today's check-ins.")
        lay.addWidget(c)

    def _reminders(self, lay):
        c = Card("Water reminders")
        c.row("Remind me to drink water", self._toggle("reminders.enabled", "Water reminders"))
        c.row("How often", self._segments("reminders.interval", [(30, "30"), (45, "45"), (60, "60"), (90, "90")], "Reminder interval in minutes"),
              "In minutes.")
        c.row("Reminder sound", self._toggle("sound.reminder_sound", "Reminder sound"))
        c.row("Wait for a good moment", self._toggle("reminders.smart", "Wait for a good moment"),
              "Hold reminders during full-screen videos and while you are away.")
        c.row("Try it", self._button("Show a reminder now", self.app.preview_reminder))
        lay.addWidget(c)
        c = Card("Messages")
        c.row("Use my nickname", self._toggle("reminders.personalized", "Personalised messages"), "Mix in messages that call you by your nickname.")
        c.row("Language", self._segments("reminders.language", [("english", "English"), ("hinglish", "Hinglish"), ("both", "Both")], "Message language"),
              "Paani pi lo! 💧")
        self.messages = QPlainTextEdit()
        self.messages.setAccessibleName("Reminder messages, one per line")
        self.messages.setMinimumHeight(190)
        self.messages.setPlainText("\n".join(self.s.get("reminders.messages") or DEFAULT_MESSAGES))
        self._msg_timer = QTimer(self, singleShot=True, interval=500)
        self._msg_timer.timeout.connect(self._save_messages)
        self.messages.textChanged.connect(self._msg_timer.start)
        self._sync["reminders.messages"] = lambda v: None if self.messages.hasFocus() else self._fill_messages(v)
        hint = QLabel("One message per line. You can write {nickname}, {cat} and {interval}; {nicknameee} stretches the nickname out.", wordWrap=True)
        hint.setFont(theme.font(12))
        hint.setStyleSheet("color: #7d6c8f; padding: 4px 0;")
        c.lay.addWidget(hint)
        c.lay.addWidget(self.messages)
        c.row("", self._button("Restore original messages", lambda: self._fill_messages([], True)))
        lay.addWidget(c)

    def _fill_messages(self, v, save=False):
        self.messages.blockSignals(True)
        self.messages.setPlainText("\n".join(v or DEFAULT_MESSAGES))
        self.messages.blockSignals(False)
        if save:
            self.s.set("reminders.messages", [])

    def _save_messages(self):
        lines = [x.strip() for x in self.messages.toPlainText().splitlines() if x.strip()]
        self.s.set("reminders.messages", [] if lines == DEFAULT_MESSAGES else lines)

    def _animations(self, lay):
        c = Card("Movement")
        c.row("Do things on her own", self._toggle("animations.random_movement", "Random movements"), "Short strolls near her spot, stretches and looking around.")
        c.row("How often", self._segments("animations.frequency", [(1, "Rarely"), (2, "Sometimes"), (3, "Often")], "Movement frequency"))
        c.row("Notice the mouse", self._toggle("animations.follow_cursor", "React to the mouse cursor"))
        c.row("Calmer animations", self._toggle("animations.reduced", "Reduce animation intensity"), "No walking or jumping on her own, and fewer hearts.")
        lay.addWidget(c)
        c = Card("Sleep")
        c.row("Sleep mode", self._toggle("animations.sleep_mode", "Sleep mode"), "She curls up and naps until you wake her.")
        c.row("Remind me while she sleeps", self._toggle("reminders.during_sleep_mode", "Reminders during sleep mode"))
        lay.addWidget(c)

    def _time(self, key, name):
        w = QTimeEdit(QTime.fromString(self.s.get(key), "HH:mm"))
        w.setDisplayFormat("hh:mm AP")
        w.setAccessibleName(name)
        w.setFixedWidth(110)
        w.setAlignment(Qt.AlignCenter)
        w.timeChanged.connect(lambda t: self.s.set(key, t.toString("HH:mm")))
        self._sync[key] = lambda v: w.setTime(QTime.fromString(v, "HH:mm"))
        return w

    def _sound(self, lay):
        c = Card("Sounds")
        c.row("Sounds", self._toggle("sound.enabled", "All sounds"), "Soft meows, purrs and chimes.")
        c.row("Volume", self._slider("sound.volume", 0, 100, 5, "%", "Volume"))
        c.row("Listen", self._button("Play a meow", lambda: self.app.sounds.play("meow")))
        lay.addWidget(c)
        c = Card("Quiet hours")
        c.row("Use quiet hours", self._toggle("quiet_hours.enabled", "Quiet hours"),
              "She sleeps silently. A reminder that comes due waits until quiet hours end.")
        c.row("From", self._time("quiet_hours.start", "Quiet hours start"))
        c.row("Until", self._time("quiet_hours.end", "Quiet hours end"))
        lay.addWidget(c)
        c = Card("Do not disturb")
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 6, 0, 0)
        for text, m in (("30 minutes", 30), ("1 hour", 60), ("Until I resume", None)):
            h.addWidget(self._button(text, lambda _=False, m=m: self.app.pause_reminders(m)))
        h.addWidget(self._button("Resume", self.app.resume_reminders, "primary"))
        h.addStretch()
        self.dnd = c.row("Pause reminders", None, " ")
        self.dnd_label = self.dnd.findChildren(QLabel)[1]
        c.lay.addWidget(row)
        lay.addWidget(c)
        self.app.reminders.status_changed.connect(self._dnd_text)
        self._dnd_text()

    def _dnd_text(self):
        self.dnd_label.setText(f"Next reminder: {self.app.reminders.status_text().lower()}.")

    def _system(self, lay):
        c = Card("Windows")
        c.row("Start with Windows", self._toggle("system.start_with_windows", "Start with Windows"))
        c.row("Run in the background", self._toggle("system.run_in_background", "Run in background"),
              "Keep reminding me even while the cat is hidden.")
        c.row("Tray icon", self._toggle("system.tray_icon", "Show tray icon"), "Without it, right-click the cat for the menu.")
        lay.addWidget(c)
        c = Card("Mimi")
        c.row("New versions", self._button("Open the download page", lambda: QDesktopServices.openUrl(QUrl(RELEASES_URL))),
              f"You have version {VERSION}. Mimi never goes online by herself.")
        c.row("Reset settings", self._button("Reset", self._reset), "Back to how she first arrived.")
        c.row("Say goodbye for now", self._button("Exit Mimi", lambda: self.app.quit("Exit in settings")), "Reminders stop until you open her again.")
        lay.addWidget(c)

    def _reset(self):
        box = QMessageBox(QMessageBox.Question, "Reset settings", "Reset every setting, including names and messages?", parent=self)
        yes = box.addButton("Reset", QMessageBox.AcceptRole)
        box.setDefaultButton(box.addButton("Keep them", QMessageBox.RejectRole))
        box.exec()
        if box.clickedButton() is yes:
            self.s.reset()

    def closeEvent(self, e):
        """Closing only hides this window; Mimi keeps living on the desktop."""
        if self._msg_timer.isActive():
            self._save_messages()
        self.leave_extra_pages()
        self.s.save()
        e.accept()
