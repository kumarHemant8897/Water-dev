"""Wires everything together. Owns the lifetime of every window, timer and manager."""
from __future__ import annotations

from PySide6.QtCore import QObject, QPoint, QTimer

from core.animation_manager import ACTION, AMBIENT, DRAG, IDLE, REMINDER, AnimationLibrary, AnimationManager
from core.extras import Extras
from core.interaction_manager import WAKE_LINES, Brain, InteractionManager
from core.pet_state_manager import PetStateManager
from core.reminder_manager import ReminderManager, fill, pick_message
from core.settings_manager import SettingsManager, StateStore
from core.sleep_wake_manager import SleepWakeManager
from core.startup_manager import StartupManager
from ui.cat_widget import CatWidget
from ui.interaction_panel import InteractionPanel
from ui.settings_window import SettingsWindow
from ui.speech_bubble import SpeechBubble
from ui.tray_manager import TrayManager, build_menu, fill_menu
from ui.welcome_window import WelcomeWindow
from utils import screen_utils
from utils.sound_utils import SoundPlayer
from utils.system_utils import fullscreen_app_running, idle_seconds, log

BUBBLE_SECONDS = 14
THANKS = "Yayyyy! Proud of you! ❤️"


AWAY = 5 * 60  # seconds without keyboard or mouse before reminders wait for her return


class MimiApp(QObject):
    def __init__(self, qapp, instance=None, startup=None, interval_seconds=None):
        super().__init__()
        self.qapp = qapp
        self.hidden = False  # hidden for this session
        self._peeking = False  # shown only for a reminder
        self._reminding = False
        self._helper = None  # (id, text) when the reminder on screen is not about water
        self._snoozed = {}
        self.running = False
        self.extras = None
        self.settings = SettingsManager()
        self.store = StateStore()
        self.startup = startup or StartupManager()
        self.pet = PetStateManager(self.store)
        self.reminders = ReminderManager(self.settings, self.store, interval_seconds=interval_seconds)
        self.reminders.held = self._held
        self.sounds = SoundPlayer(self.settings, muted=self.reminders.quiet)
        self.anim = AnimationManager(AnimationLibrary())
        self.anim.reduced = self.settings.get("animations.reduced")
        self.cat = CatWidget(self.anim, self.settings)
        self.bubble = SpeechBubble(self.settings.get("general.always_on_top"))
        self.interactions = InteractionManager(self)
        self.brain = Brain(self)
        self.panel = InteractionPanel(self)
        self.menu = build_menu(self, tray=False)
        self.tray = TrayManager(self)
        self.system = SleepWakeManager(qapp, instance)
        self.extras = Extras(self)
        self.settings_window = None
        self.welcome = None
        self._drag_from_sleep = False
        self._closed = False
        self._restore_position()

        self._zzz = QTimer(self, interval=2300)
        self._zzz.timeout.connect(lambda: self.pet.asleep and self.anim.state.startswith("sleeping") and self.cat.emit("zzz", 1))
        self._house = QTimer(self, interval=30_000)
        self._house.timeout.connect(self._housekeeping)
        self._screens = QTimer(self, singleShot=True, interval=700)
        self._screens.timeout.connect(self._display_changed)
        self._peek_end = QTimer(self, singleShot=True)
        self._peek_end.timeout.connect(self._end_peek)
        self._announce = QTimer(self, singleShot=True, interval=700)
        self._announce.timeout.connect(self._show_reminder_bubble)
        self._reminder_text = ""

        c = self.cat
        c.clicked.connect(self.interactions.click)
        c.click_settled.connect(self.interactions.click_settled)
        c.double_clicked.connect(self.toggle_panel)
        c.menu_requested.connect(self._context_menu)
        c.drag_started.connect(self._drag_started)
        c.drag_ended.connect(self._drag_ended)
        c.moved.connect(self.bubble.reposition)
        self.anim.finished.connect(lambda _s: QTimer.singleShot(1200, self.sync_sleep))
        self.reminders.due.connect(self._reminder_due)
        self.reminders.status_changed.connect(self.tray.refresh)
        self.bubble.drank.connect(self._accepted)
        self.bubble.snoozed.connect(self._snooze)
        self.bubble.closed.connect(self._bubble_closed)
        self.settings.changed.connect(self._setting)
        self.system.woke.connect(self._woke)
        self.system.clock_changed.connect(self.reminders.check)
        self.system.show_requested.connect(self._second_launch)
        self.system.quit_requested.connect(lambda: self.quit("asked by the installer or --quit"))
        qapp.screenAdded.connect(self._watch_screen)
        qapp.screenRemoved.connect(lambda _s: self._screens.start())
        for s in qapp.screens():
            self._watch_screen(s, first=True)
        qapp.aboutToQuit.connect(self.shutdown)

    # -- start and stop ---------------------------------------------------
    def start(self):
        self.extras.unpack_gift()
        if not self.settings.get("general.welcomed"):
            self.welcome = WelcomeWindow(self.settings)
            self.welcome.finished.connect(self._welcomed)
            self.welcome.show()
            self.welcome.raise_()
            self.welcome.activateWindow()
            return
        if self.settings.get("system.start_with_windows"):
            self.startup.refresh_path()
        self._begin()

    def _welcomed(self):
        self.settings.set("general.welcomed", True)
        self.startup.set_enabled(self.settings.get("system.start_with_windows"))
        self.settings.save()
        self.welcome.deleteLater()
        self.welcome = None
        self._begin()
        self.reminders.restart_countdown()
        self.anim.play("happy", ACTION)
        self.cat.emit("heart", 9)
        self.interactions.say(["Hi hi hi! I live here now! 🐾"], 5)
        self.sounds.play("meow")

    def _begin(self):
        self._apply_visibility()
        self.reminders.start()
        self._house.start()
        self.running = True
        self.extras.begin()
        if self.should_sleep():
            self.pet.set_asleep(True)
            self.anim.set_base("sleeping")
            self._zzz.start()

    def quit(self, why="settings"):
        log.info("Closing: %s", why)
        self.shutdown()
        self.qapp.quit()

    def shutdown(self):
        if self._closed:
            return
        self._closed = True
        try:
            self._save_position()
            self.reminders.stop()
            self.settings.save()
        except Exception:
            log.exception("Problem while closing")
        self.brain.stop()
        self.extras.close()
        self.anim.stop()
        for t in (self._zzz, self._house, self._screens, self._peek_end, self._announce):
            t.stop()
        self.sounds.stop()
        self.tray.set_visible(False)
        self.system.close()
        for w in (self.bubble, self.panel, self.cat, self.settings_window, self.welcome):
            if w is not None:
                w.blockSignals(True)
                w.hide()
        log.info("Goodbye")

    # -- position and display --------------------------------------------
    def _point(self, key):
        v = self.store.get(key)
        if isinstance(v, list) and len(v) == 2 and all(isinstance(i, int) for i in v):
            return QPoint(*v)
        return None

    def _restore_position(self):
        size = self.cat.size_px
        saved = self.settings.get("general.remember_position")
        self._wanted_home = (saved and self._point("home")) or screen_utils.default_feet(size)
        self.home = screen_utils.clamp_feet(self._wanted_home, size)
        self.cat.move_feet(screen_utils.clamp_feet((saved and self._point("feet")) or self.home, size))

    def _save_position(self):
        h, f = self._wanted_home, self.cat.feet
        self.store.update(home=[h.x(), h.y()], feet=[f.x(), f.y()])

    def _watch_screen(self, screen, first=False):
        screen.availableGeometryChanged.connect(lambda _g: self._screens.start())
        if not first:
            self._screens.start()

    def _display_changed(self):
        if not self.qapp.screens() or self.cat.dragging:
            return
        self.brain.halt()
        old, size = self.home, self.cat.size_px
        self.home = screen_utils.clamp_feet(self._wanted_home, size)  # also returns to a reconnected monitor
        self.cat.move_feet(self.home if self.home != old else screen_utils.clamp_feet(self.cat.feet, size))
        self.extras.arrange()

    # -- visibility -------------------------------------------------------
    def _apply_visibility(self):
        show = (self.settings.get("general.cat_enabled") and not self.hidden) or self._peeking
        if show and not self.cat.isVisible():
            self.cat.show()
            self.anim.start()
            self.brain.start()
            if self.pet.asleep:
                self._zzz.start()
        elif not show and self.cat.isVisible():
            self.brain.stop()
            self.bubble.dismiss()
            self.panel.hide()
            self.cat.hide()
            self.anim.stop()
            self._zzz.stop()
            self.extras.stop_game(quiet=True)
        if self.running:
            self.extras.arrange()

    def peeking(self):
        return self._peeking

    def _housekeeping(self):
        self.sync_sleep()
        now = self.reminders.mono()
        for k, (at, text) in list(self._snoozed.items()):
            if now >= at and not self._reminding:
                del self._snoozed[k]
                return self.helper_due(k, text)
        self.extras.house()

    def show_cat(self):
        self.hidden = self._peeking = False
        self.settings.set("general.cat_enabled", True)
        self._apply_visibility()

    def hide_cat(self):
        self.hidden, self._peeking = True, False
        self._need_tray()
        self._apply_visibility()

    def _end_peek(self):
        if self._peeking and not self._reminding:
            self._peeking = False
            self._apply_visibility()

    def _second_launch(self):
        if self.welcome:
            return self.welcome.activateWindow()
        self.show_cat()
        self.open_settings()

    # -- sleep ------------------------------------------------------------
    def should_sleep(self):
        return self.settings.get("animations.sleep_mode") or self.reminders.quiet() or self.extras.focus.phase == "focus"

    def sync_sleep(self):
        if self._closed or self._reminding or self.cat.dragging:
            return
        if self.should_sleep():
            if not self.pet.asleep and self.anim.priority == IDLE:
                self.fall_asleep()
        elif self.pet.asleep and not self.brain._nap_until:
            self.wake(silent=True)

    def fall_asleep(self):
        self.brain.halt()
        self.pet.set_asleep(True)
        self.anim.base = "sleeping"
        if not self.anim.play("yawning", AMBIENT):
            self.anim.set_base("sleeping")
        self._zzz.start()

    def wake(self, silent=False):
        if not self.pet.asleep:
            return
        self.pet.set_asleep(False)
        self.brain._nap_until = 0
        self._zzz.stop()
        self.anim.set_base("idle")
        if not silent:
            self.anim.play("yawning", ACTION, lambda: self.anim.play("stretching", AMBIENT, flip=self.cat.face_left()))
            self.interactions.say(WAKE_LINES)

    # -- talking and reminding --------------------------------------------
    def say(self, text, seconds=3.4):
        if self.cat.isVisible():
            self.bubble.say(fill(text, self.settings), seconds, self.cat)

    def reminder_active(self):
        return self._reminding

    def busy(self):
        return (self._reminding or self.cat.dragging or self.panel.isVisible() or self.menu.isVisible()
                or self.bubble.isVisible() or bool(self.extras.game) or self.extras.breath.isVisible() or fullscreen_app_running())

    def _held(self):
        if self.settings.get("animations.sleep_mode") and not self.settings.get("reminders.during_sleep_mode"):
            return True
        if self.extras and self.extras.focus.phase == "focus":
            return True
        if self.settings.get("reminders.smart") and (fullscreen_app_running() or idle_seconds() > AWAY):
            return True
        visible = self.settings.get("general.cat_enabled") and not self.hidden
        return not visible and not self.settings.get("system.run_in_background")

    def preview_reminder(self):
        """'Show a reminder now' in settings; the real schedule is untouched unless she drinks."""
        if not self._reminding:
            self.reminders.showing = True
            self._reminder_due(fill(pick_message(self.settings), self.settings))

    def helper_due(self, key, text):
        """Eyes, stretch, lunch and the user's own reminders."""
        if self._reminding:
            self._snoozed[key] = (self.reminders.mono() + 60, text)
            return
        self._reminder_due(text, helper=(key, text))

    def _reminder_due(self, text, helper=None):
        if self._reminding:  # water while another reminder is showing: a moment later
            self.reminders.snooze(1)
            return
        self._reminding, self._helper = True, helper
        self.extras.stop_game(quiet=True)
        self.extras.breath.isVisible() and self.extras.breath._end(False)
        self._reminder_text = text
        self.pet.thirsty = helper is None
        self.panel.hide()
        self._peek_end.stop()
        if not self.cat.isVisible():
            self._peeking = True
            self._apply_visibility()
        self.brain.halt()
        self.wake(silent=True)
        self.anim.play("attention", REMINDER)
        self._announce.start()

    def _show_reminder_bubble(self):
        if not self._reminding:
            return
        helper = self._helper is not None
        self.bubble.say(self._reminder_text, BUBBLE_SECONDS, self.cat, reminder=True, drop=not helper,
                        button="Done!" if helper else "I drank water!")
        self.cat.emit("star" if helper else "drop", 6)
        self.sounds.play("reminder")

    def _finish_reminder(self):
        self._reminding, self._helper = False, None
        self.pet.thirsty = False
        self._announce.stop()
        self.anim.release("attention")

    def _bubble_closed(self, was_reminder):
        if was_reminder:
            if not self._helper:
                self.reminders.dismiss()
            self._finish_reminder()
            QTimer.singleShot(1500, self.sync_sleep)
            self._peek_end.start(1200)

    def _accepted(self):
        if not self._helper:
            return self.drank_water()
        self._finish_reminder()
        self.wake(silent=True)
        self.anim.play("happy", ACTION)
        self.cat.emit("heart", 8)
        self.say("Good job! I'm proud of you! 💗", 3.2)
        self.sounds.play("yay")
        self._peek_end.start(4200)

    def _snooze(self):
        helper = self._helper
        self._finish_reminder()
        if helper:
            self._snoozed[helper[0]] = (self.reminders.mono() + 600, helper[1])
        else:
            self.reminders.snooze(10)
        QTimer.singleShot(1500, self.sync_sleep)
        self._peek_end.start(1200)

    def drank_water(self):
        """From the bubble's button or the menu."""
        if self._reminding and self._helper:  # keep the other reminder for a moment later
            self._snoozed[self._helper[0]] = (self.reminders.mono() + 60, self._helper[1])
        self._finish_reminder()
        self.reminders.acknowledge()
        self.pet.record("drank")
        self.wake(silent=True)
        self.bubble.is_reminder = False
        self.anim.play("happy", ACTION)
        self.cat.emit("heart", 12)
        self.say(THANKS, 3.6)
        self.sounds.play("yay")
        self._peek_end.start(4500)

    def pause_reminders(self, minutes):
        if self._reminding:
            self._cancel_reminder()
        self.reminders.pause(minutes)
        self.say("Okay, I'll be quiet for a bit. 🤍", 3)

    def resume_reminders(self):
        self.reminders.resume()

    def _cancel_reminder(self):
        if not self._helper:
            self.reminders.dismiss()
        self._finish_reminder()
        self.bubble.dismiss()
        self._peek_end.start(1200)

    def _woke(self):
        log.info("Resumed from sleep")
        self.reminders.on_wake()
        self._screens.start()
        self.sync_sleep()

    # -- user input -------------------------------------------------------
    def toggle_panel(self):
        if self.panel.isVisible():
            self.panel.hide()
        elif not self._reminding:
            self.brain.halt()
            self.panel.open_near(self.cat)

    def _context_menu(self, pos):
        self.brain.halt()
        fill_menu(self.menu, self, tray=False)
        self.menu.popup(pos)

    def pet_from_tray(self):
        self.show_cat()
        self.interactions.pet()

    def open_settings(self):
        real = self.startup.is_enabled()
        self.settings.blockSignals(True)  # the registry is the truth, e.g. after a change in Task Manager
        self.settings.set("system.start_with_windows", real)
        self.settings.blockSignals(False)
        if self.settings_window is None:
            self.settings_window = SettingsWindow(self)
        self.settings_window._external("system.start_with_windows", real)
        w = self.settings_window
        w.showNormal() if w.isMinimized() else w.show()
        w.raise_()
        w.activateWindow()
        w.setFocus()

    def _drag_started(self):
        self.brain.halt()
        self.panel.hide()
        self.extras.stop_game(quiet=True)
        self.extras.home.hide()
        self._drag_from_sleep = self.pet.asleep
        self.wake(silent=True)
        self.anim.play("dragged", DRAG)

    def _drag_ended(self):
        self.anim.release("dragged")
        self._wanted_home = self.home = QPoint(self.cat.feet)
        self._save_position()
        if self._reminding:
            self.anim.play("attention", REMINDER)
        else:
            self.pet.record("drag")
            if self._drag_from_sleep:
                self.fall_asleep()
        self.bubble.reposition()
        self.extras.arrange()

    # -- settings ---------------------------------------------------------
    def _setting(self, key, v):
        if key == "general.cat_size":
            self.brain.halt()
            self.cat.set_size(v)
            self.home = screen_utils.clamp_feet(self._wanted_home, v)
            self.cat.move_feet(screen_utils.clamp_feet(self.cat.feet, v))
        elif key == "general.opacity":
            self.cat.setWindowOpacity(v / 100)
        elif key == "general.always_on_top":
            self.cat.apply_flags()
            self.bubble.apply_flags(v)
        elif key == "general.cat_enabled":
            self.hidden = False
            self._apply_visibility()
            if not v:
                self._need_tray()
        elif key == "animations.reduced":
            self.anim.reduced = v
        elif key == "animations.frequency":
            self.brain._plan()
        elif key == "animations.sleep_mode":
            if v and not self.pet.asleep and not self._reminding:
                self.fall_asleep()
            elif not v:
                self.sync_sleep()
        elif key.startswith("quiet_hours"):
            self.sync_sleep()
        elif key == "reminders.enabled" and not v and self._reminding:
            self._cancel_reminder()
        elif key == "system.start_with_windows":
            if not self.startup.set_enabled(v):
                self.say("Hmm, Windows wouldn't let me change that.", 4)
        elif key == "system.tray_icon":
            self.tray.set_visible(v)
            if not v and not self.settings.get("general.cat_enabled"):
                self._need_tray()
        self.extras.setting(key)
        self.tray.refresh()

    def _need_tray(self):
        """Never leave her with no visible way back."""
        self.settings.set("system.tray_icon", True)
        self.tray.set_visible(True)
