"""The hourly water reminder.

Elapsed time comes from a boot-relative monotonic clock which includes sleep and hibernation and ignores
clock changes. Wall-clock timestamps are only persisted, to resume the countdown after an app restart.
A QTimer merely nudges check(); check() is idempotent, so extra or late nudges can never duplicate a reminder.
"""
from __future__ import annotations

import datetime as dt
import random

from PySide6.QtCore import QObject, QTimer, Signal

from core.companionship import HINGLISH
from utils import system_utils

GRACE_START = 60.0  # overdue at launch: let the desktop settle first
GRACE_WAKE = 15.0  # overdue after sleep, a pause or quiet hours
MAX_NAP = 60.0  # longest gap between checks (safety net if a wake event is missed)
FOREVER = -1

DEFAULT_MESSAGES = [
    "Meowww! Time to drink some water! 💧",
    "Hey human! Your little kitty says hydrate! 🐱",
    "It's been {interval}! Let's drink some water together!",
    "Your health matters to me! Take a little sip! ❤️",
    "Hydration check! Where is your water bottle?",
    "Don't forget to drink water, silly human! 🐾",
    "{nicknameee}! {cat} says drink some water! 💗",
    "Psst, {nickname}... a tiny sip for me? 💧",
    "{nickname}, you're doing amazing. Water break? 🌸",
    "Paws what you're doing, {nickname}! Sip time! 🐾",
]
INTERVAL_WORDS = {30: "half an hour", 45: "45 minutes", 60: "an hour", 90: "an hour and a half"}


def in_quiet_hours(settings, now: dt.datetime) -> bool:
    if not settings.get("quiet_hours.enabled"):
        return False
    start, end = settings.get("quiet_hours.start"), settings.get("quiet_hours.end")
    t = now.strftime("%H:%M")
    if start == end:
        return False
    return start <= t < end if start < end else (t >= start or t < end)


INTERVAL_HINDI = {30: "Aadha ghanta", 45: "Paun ghanta", 60: "Ek ghanta", 90: "Dedh ghanta"}


def fill(text, settings) -> str:
    nick = settings.get("general.nickname") or "human"
    for k, v in {"{nicknameee}": nick + nick[-1] * 3, "{nickname}": nick, "{cat}": settings.get("general.cat_name"),
                 "{interval}": INTERVAL_WORDS[settings.get("reminders.interval")],
                 "{interval_hi}": INTERVAL_HINDI[settings.get("reminders.interval")]}.items():
        text = text.replace(k, v)
    return text


def pick_message(settings, last=None, rnd=random) -> str:
    """Returns a template (not yet filled in), avoiding an immediate repeat."""
    lang = settings.get("reminders.language")
    own = settings.get("reminders.messages") or DEFAULT_MESSAGES
    pool = HINGLISH if lang == "hinglish" else own + HINGLISH if lang == "both" else own
    if not (settings.get("reminders.personalized") and settings.get("general.nickname")):
        pool = [m for m in pool if "{nickname" not in m] or \
            [m for m in DEFAULT_MESSAGES if "{nickname" not in m]
    return rnd.choice([m for m in pool if m != last] or pool)


class ReminderManager(QObject):
    due = Signal(str)  # message
    status_changed = Signal()

    def __init__(self, settings, store, mono=system_utils.monotonic, wall=system_utils.wall, parent=None,
                 interval_seconds=None):
        super().__init__(parent)
        self.settings, self.store = settings, store
        self.mono, self.wall = mono, wall
        self._interval_override = interval_seconds  # shortened intervals for tests
        self.held = lambda: False  # extra condition from the app (sleep mode, hidden cat)
        self.showing = False
        self._last_msg = None
        self._was_blocked = False
        self._timer = QTimer(self, singleShot=True)
        self._timer.timeout.connect(self.check)
        settings.changed.connect(self._on_setting)
        self._load()

    # -- schedule ---------------------------------------------------------
    @property
    def interval(self) -> float:
        return self._interval_override or self.settings.get("reminders.interval") * 60.0

    def _load(self):
        now, wall = self.mono(), self.wall()
        self._last_check = now
        saved = self.store.get("next_due", None, (int, float))
        left = self.interval if saved is None else saved - wall
        # clamp: a changed clock or interval must never push the reminder beyond one interval
        left = max(min(GRACE_START, self.interval), min(self.interval, left))
        self._due = now + left
        until = self.store.get("pause_until", 0, (int, float))
        self._pause = 0.0
        if until == FOREVER:
            self._pause = FOREVER
        elif until > wall:
            self._pause = now + min(until - wall, 3600)
        self._persist()

    def start(self):
        self._last_check = self.mono()
        self._arm()

    def stop(self):
        self._timer.stop()
        self._persist()

    def _persist(self):
        now, wall = self.mono(), self.wall()
        p = self._pause if self._pause in (0, FOREVER) else round(wall + self._pause - now)
        self.store.update(next_due=round(wall + self._due - now), pause_until=p)

    def _arm(self):
        if not self.settings.get("reminders.enabled"):
            self._timer.stop()
            return
        now = self.mono()
        waits = [MAX_NAP, max(.05, self._due - now) if not self.blocked() else MAX_NAP]
        if self._pause > 0:
            waits.append(max(.05, self._pause - now))
        self._timer.start(int(min(waits) * 1000) + 20)

    def restart_countdown(self):
        self._due = self.mono() + self.interval
        self._persist()
        self._arm()
        self.status_changed.emit()

    # -- conditions -------------------------------------------------------
    def quiet(self) -> bool:
        return in_quiet_hours(self.settings, dt.datetime.fromtimestamp(self.wall()))

    def paused(self) -> bool:
        if self._pause > 0 and self.mono() >= self._pause:
            self._pause = 0.0
        return self._pause != 0

    def blocked(self) -> bool:
        return self.paused() or self.quiet() or self.held()

    def pause(self, minutes: int | None):
        self._pause = FOREVER if minutes is None else self.mono() + minutes * 60.0
        self._was_blocked = True
        self._persist()
        self._arm()
        self.status_changed.emit()

    def resume(self):
        self._pause = 0.0
        self._persist()
        self.check()
        self.status_changed.emit()

    # -- the heart of it --------------------------------------------------
    def check(self):
        now = self.mono()
        slept = now - self._last_check > MAX_NAP + 30
        self._last_check = now
        if not self.settings.get("reminders.enabled"):
            return self._arm()
        # keep the restart timestamp honest if the wall clock was changed
        if abs(self.store.get("next_due", 0, (int, float)) - (self.wall() + self._due - now)) > 5:
            self._persist()
        blocked = self.blocked()
        if blocked:
            self._was_blocked = True
        elif now >= self._due and (slept or self._was_blocked):
            # Overdue because the laptop slept or reminders were on hold: one gentle reminder, shortly.
            self._due = now + min(GRACE_WAKE, self.interval)
            self._was_blocked = False
            self._persist()
        elif now >= self._due:
            self._due = now + self.interval  # schedule first, so nothing below can double-fire
            self._persist()
            if not self.showing:
                self._fire()
        else:
            self._was_blocked = False
        self._arm()
        self.status_changed.emit()

    def _fire(self):
        self.showing = True
        self._last_msg = pick_message(self.settings, self._last_msg)
        self.due.emit(fill(self._last_msg, self.settings))

    def on_wake(self):
        """Called on a Windows resume event; safe to call any number of times."""
        self.check()

    def acknowledge(self):
        """'I drank water!'"""
        self.showing = False
        n = self.count_today() + 1
        past = {k: v for k, v in sorted(self.store.get("history", {}, dict).items()) if k != self._today()}
        self.store.update(day=self._today(), count=n, history={**dict(list(past.items())[-29:]), self._today(): n})
        self.restart_countdown()

    def snooze(self, minutes=10):
        """'In 10 min': one more nudge soon, then back to the normal rhythm."""
        self.showing = False
        self._due = self.mono() + min(minutes * 60.0, self.interval)
        self._persist()
        self._arm()
        self.status_changed.emit()

    def dismiss(self):
        """Ignored: the next reminder is already scheduled."""
        self.showing = False
        self.status_changed.emit()

    # -- info -------------------------------------------------------------
    def _today(self):
        return dt.date.fromtimestamp(self.wall()).isoformat()

    def count_today(self) -> int:
        return self.store.get("count", 0, int) if self.store.get("day") == self._today() else 0

    def week(self) -> list[tuple[str, int]]:
        """The last seven days, oldest first: (weekday initial, check-ins)."""
        today, h = dt.date.fromtimestamp(self.wall()), self.store.get("history", {}, dict)
        out = []
        for i in range(6, -1, -1):
            d = today - dt.timedelta(i)
            n = h.get(d.isoformat(), 0)
            out.append((d.strftime("%a")[0], n if isinstance(n, int) else 0))
        return out[:-1] + [(out[-1][0], self.count_today())]

    def seconds_left(self) -> float:
        return max(0.0, self._due - self.mono())

    def status_text(self) -> str:
        if not self.settings.get("reminders.enabled"):
            return "Off"
        if self.paused():
            if self._pause == FOREVER:
                return "Paused"
            return f"Paused for {max(1, round((self._pause - self.mono()) / 60))} min"
        if self.quiet():
            return "Resting (quiet hours)"
        if self.held():
            return "Resting"
        m = round(self.seconds_left() / 60)
        return "Any moment now" if m < 1 else "1 minute" if m == 1 else f"{m} minutes"

    def _on_setting(self, key, _):
        if key in ("reminders.interval", "reminders.enabled"):
            self.restart_countdown()
        elif key.startswith("quiet_hours"):
            self.check()
