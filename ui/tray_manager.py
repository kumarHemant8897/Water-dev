"""System tray icon and the menu shared with right-clicking the cat."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from ui import theme
from utils.system_utils import resource_path


def _style(menu):
    menu.setWindowFlags(menu.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
    menu.setAttribute(Qt.WA_TranslucentBackground)  # real rounded corners
    menu.setStyleSheet(theme.MENU)


def build_menu(app, tray: bool) -> QMenu:
    m = QMenu()
    _style(m)
    m.aboutToShow.connect(lambda: fill_menu(m, app, tray))
    if tray:
        fill_menu(m, app, tray)
    else:
        m.addAction("Mimi")  # popup() needs something to measure; filled just before showing
    return m


def fill_menu(m: QMenu, app, tray):
    m.clear()
    name = app.settings.get("general.cat_name")
    i, rem = app.interactions, app.reminders

    def add(menu, text, fn, on=True):
        a = menu.addAction(text)
        a.triggered.connect(lambda *_: fn())
        a.setEnabled(on)
        return a
    seen = app.cat.isVisible()
    if tray:
        add(m, f"Show {name}", app.show_cat, not seen)
        add(m, f"Hide {name}", app.hide_cat, seen)
        m.addSeparator()
        add(m, f"Pet {name}", app.pet_from_tray)
    else:
        x = app.extras
        k = x.keepsakes
        gifts = [("Open when...", x.open_letters, k.all("envelopes")), ("Read me a love note", x.love_note, k.all("notes")),
                 ("Show me a photo", x.show_photo, k.photos()), ("Play the voice note", x.play_voice, k.voice())]
        for text, fn, have in gifts:
            if have:
                add(m, text, fn)
        if any(have for _, _, have in gifts):
            m.addSeparator()

        def group(title):
            g = m.addMenu(title)
            _style(g)
            return g
        add(m, f"Pet {name}", i.pet)
        add(m, "Give a treat", i.treat)
        add(m, "Give water", i.give_water)
        g = group("Play")
        add(g, "Bat the yarn", i.play)
        add(g, "Throw the yarn", x.throw_yarn)
        add(g, "Laser pointer", x.play_laser)
        if x.game:
            add(g, "Stop the game", x.stop_game)
        g = group("Little things")
        add(g, "Fortune cookie", x.fortune)
        add(g, "Breathe together", x.breathe)
        add(g, "How are you feeling?", lambda: x.mood.open_by(app.cat))
        add(g, "To-do list", lambda: x.todo.open_by(app.cat))
        g = group("Focus time")
        if x.focus.phase:
            left = g.addAction(f"{'Focus' if x.focus.phase == 'focus' else 'Break'}: {max(1, round(x.focus.left() / 60))} min left")
            left.setEnabled(False)
            add(g, "Stop", x.stop_focus)
        else:
            for mins in (15, 25, 45):
                add(g, f"{mins} minutes", lambda mins=mins: x.start_focus(mins))
        if app.pet.asleep:
            add(m, "Wake up", i.wake)
        else:
            add(m, "Go to sleep", i.sleep)
    m.addSeparator()
    on = app.settings.get("reminders.enabled")
    status = m.addAction(f"Next water reminder: {rem.status_text().lower()}")
    status.setEnabled(False)
    add(m, "I drank water!", app.drank_water, on)
    if rem.paused():
        add(m, "Resume reminders", app.resume_reminders, on)
    else:
        sub = m.addMenu("Pause reminders")
        _style(sub)
        sub.setEnabled(on)
        for text, mins in (("For 30 minutes", 30), ("For 1 hour", 60), ("Until I resume", None)):
            add(sub, text, lambda mins=mins: app.pause_reminders(mins))
    m.addSeparator()
    add(m, "Settings", app.open_settings)
    if not tray:
        add(m, f"Hide {name}", app.hide_cat)
    add(m, "Exit", lambda: app.quit("Exit in the menu"))


class TrayManager(QObject):
    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self.icon = QSystemTrayIcon(QIcon(str(resource_path("assets", "icons", "mimi.ico"))), self)
        self.menu = build_menu(app, tray=True)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        self.set_visible(app.settings.get("system.tray_icon"))
        self.refresh()

    def refresh(self):
        x = self.app.extras
        if x and x.focus.phase:
            what = "Focus" if x.focus.phase == "focus" else "Break"
            return self.icon.setToolTip(f"{self.app.settings.get('general.cat_name')}\n{what}: {max(1, round(x.focus.left() / 60))} min left")
        self.icon.setToolTip(f"{self.app.settings.get('general.cat_name')}\nNext water reminder: "
                             f"{self.app.reminders.status_text().lower()}")

    def set_visible(self, on):
        self.icon.setVisible(on)

    def _activated(self, reason):
        if reason == QSystemTrayIcon.DoubleClick:
            self.app.open_settings()
        elif reason == QSystemTrayIcon.Trigger and not self.app.cat.isVisible():
            self.app.show_cat()
