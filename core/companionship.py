"""Plain logic behind version 1.1: friendship, extra reminders, focus sessions, seasons, greetings, fortunes."""
from __future__ import annotations

import datetime as dt
import random
import re
import uuid

from PySide6.QtCore import QObject, QTimer, Signal

from utils import system_utils

LEVELS = [0, 15, 40, 80, 140, 220, 330]
TITLES = ["New friends", "Good friends", "Close friends", "Cuddle buddies", "Best friends", "Soulmates", "Forever friends"]
OUTFITS = [("none", "Nothing", 1), ("ribbon", "Ribbon", 1), ("glasses", "Glasses", 1), ("flower_crown", "Flowers", 2), ("scarf", "Scarf", 2),
           ("headphones", "Headphones", 3), ("party_hat", "Party hat", 3), ("santa_hat", "Santa hat", 4), ("crown", "Crown", 5)]
TRICKS = {"butterfly": 2, "boxed": 2, "scratching": 3}
POINTS = {"pet": 1, "treat": 1, "play": 2, "water": 1, "click": 1, "drank": 3, "visit": 2, "game": 2}


class Friendship(QObject):
    level_up = Signal(int)

    def __init__(self, store, wall=system_utils.wall, parent=None):
        super().__init__(parent)
        self.store, self.wall = store, wall

    @property
    def points(self):
        return max(0, self.store.get("friendship", 0, int))

    @property
    def level(self):
        return sum(self.points >= p for p in LEVELS)

    def title(self):
        return TITLES[self.level - 1]

    def progress(self) -> float:
        lv, p = self.level, self.points
        return 1.0 if lv == len(LEVELS) else (p - LEVELS[lv - 1]) / (LEVELS[lv] - LEVELS[lv - 1])

    def add(self, kind):
        """Each kind of attention counts at most once every ten minutes, so there is nothing to grind."""
        now, seen = self.wall(), self.store.get("friendship_seen", {}, dict)
        last = seen.get(kind, 0)
        if kind not in POINTS or isinstance(last, (int, float)) and 0 <= now - last < 600:
            return
        before = self.level
        self.store.update(friendship=self.points + POINTS[kind], friendship_seen={**seen, kind: round(now)})
        if self.level > before:
            self.level_up.emit(self.level)

    def unlocked(self, outfit):
        return any(k == outfit and self.level >= lv for k, _, lv in OUTFITS)

    def news(self, level):
        return [name.lower() for _, name, lv in OUTFITS if lv == level] + \
               [{"butterfly": "chasing butterflies", "boxed": "hiding in boxes", "scratching": "her scratching post"}[k]
                for k, lv in TRICKS.items() if lv == level]


# -- extra reminders -------------------------------------------------------
PRESETS = [{"text": "Rest your eyes for a moment 👀", "kind": "every", "minutes": 60, "on": False},
           {"text": "Time for a big stretch! 🐾", "kind": "every", "minutes": 90, "on": False},
           {"text": "Lunch time! Go eat something yummy 🍱", "kind": "at", "time": "13:00", "on": False}]
LATE = 2 * 3600  # a missed "at 21:00" is still shown up to two hours later


def clean_helpers(v):
    out = []
    for x in v if isinstance(v, list) else []:
        if not isinstance(x, dict) or not isinstance(x.get("text"), str) or not x["text"].strip():
            continue
        h = {"id": x["id"] if isinstance(x.get("id"), str) and x["id"] else uuid.uuid4().hex[:8], "text": x["text"].strip()[:120],
             "on": x.get("on") is True, "kind": "at" if x.get("kind") == "at" else "every"}
        m = x.get("minutes")
        h["minutes"] = max(5, min(480, m)) if isinstance(m, int) and not isinstance(m, bool) else 60
        t = x.get("time")
        h["time"] = t if isinstance(t, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) else "13:00"
        out.append(h)
    return out[:20]


class HelperReminders(QObject):
    """'Every N minutes' runs on the monotonic clock, 'at HH:MM' on the wall clock, once per day."""
    due = Signal(str, str)  # id, text

    def __init__(self, store, mono=system_utils.monotonic, wall=system_utils.wall, parent=None):
        super().__init__(parent)
        self.store, self.mono, self.wall = store, mono, wall
        self.items = clean_helpers(store.get("helpers", PRESETS, list))
        self._next = {}
        self.blocked = lambda: False  # quiet hours, a pause, a focus session, a full-screen film...
        self.busy = lambda: False  # another reminder is on screen
        self._plan()

    def set_items(self, items):
        old = {h["id"]: h for h in self.items}
        self.items = clean_helpers(items)
        for h in self.items:
            if h != old.get(h["id"]):
                self._next.pop(h["id"], None)
                self._skip_past(h)
        self.store.update(helpers=self.items)
        self._plan()

    def _skip_past(self, h):
        """Switching on 'at 13:00' in the afternoon starts tomorrow."""
        now = dt.datetime.fromtimestamp(self.wall())
        done = {k: v for k, v in self.store.get("helpers_done", {}, dict).items() if k != h["id"]}
        if now.strftime("%H:%M") >= h["time"]:
            done[h["id"]] = now.date().isoformat()
        self.store.update(helpers_done=done)

    def _plan(self):
        now = self.mono()
        for h in self.items:
            if h["on"] and h["kind"] == "every":
                self._next.setdefault(h["id"], now + h["minutes"] * 60)
            else:
                self._next.pop(h["id"], None)
        self._next = {k: v for k, v in self._next.items() if any(h["id"] == k for h in self.items)}

    def check(self):
        """At most one reminder per call."""
        if self.busy():
            return
        now, wall = self.mono(), dt.datetime.fromtimestamp(self.wall())
        done, today = self.store.get("helpers_done", {}, dict), wall.date().isoformat()
        for h in self.items:
            if not h["on"]:
                continue
            if h["kind"] == "at":
                hh, mm = map(int, h["time"].split(":"))
                late = (wall - wall.replace(hour=hh, minute=mm, second=0, microsecond=0)).total_seconds()
                if 0 <= late <= LATE and done.get(h["id"]) != today:  # the time was chosen on purpose: quiet hours only mute it
                    self.store.update(helpers_done={**done, h["id"]: today})
                    return self.due.emit(h["id"], h["text"])
            elif now >= self._next.get(h["id"], now + 1) and not self.blocked():
                self._next[h["id"]] = now + h["minutes"] * 60
                return self.due.emit(h["id"], h["text"])


class FocusTimer(QObject):
    changed = Signal()
    finished = Signal(str)  # "focus" or "break"

    def __init__(self, mono=system_utils.monotonic, parent=None):
        super().__init__(parent)
        self.mono, self.phase, self._end = mono, None, 0.0
        self._t = QTimer(self, singleShot=True)
        self._t.timeout.connect(self.check)

    def start(self, minutes, phase="focus"):
        self.phase, self._end = phase, self.mono() + minutes * 60
        self._arm()
        self.changed.emit()

    def stop(self):
        self.phase = None
        self._t.stop()
        self.changed.emit()

    def left(self):
        return max(0.0, self._end - self.mono()) if self.phase else 0.0

    def _arm(self):
        self._t.start(int(min(30.0, self.left()) * 1000) + 20)

    def check(self):
        if not self.phase:
            return
        if self.mono() < self._end:
            self._arm()
            return self.changed.emit()
        phase, self.phase = self.phase, None
        self.changed.emit()
        self.finished.emit(phase)


# -- the calendar ----------------------------------------------------------
DIWALI = {2026: (11, 8), 2027: (10, 29), 2028: (10, 17), 2029: (11, 5), 2030: (10, 26), 2031: (11, 14), 2032: (11, 2), 2033: (10, 22),
          2034: (11, 10), 2035: (10, 30)}


def is_diwali(d: dt.date):
    """Two days before to two days after."""
    m = DIWALI.get(d.year)
    return bool(m) and abs((d - dt.date(d.year, *m)).days) <= 2


def season(d: dt.date, choice="auto"):
    """Which little things drift past: snow, petals, leaves or none."""
    if choice != "auto":
        return choice if choice in ("snow", "petals", "leaves") else None
    return {12: "snow", 1: "snow", 2: "petals", 3: "petals", 4: "petals", 10: "leaves", 11: "leaves"}.get(d.month)


def festive_outfit(d: dt.date):
    return "santa_hat" if d.month == 12 and 20 <= d.day <= 26 else "party_hat" if (d.month, d.day) in ((12, 31), (1, 1)) else None


GREETINGS = {
    "morning": ["Good morning, {nickname}! ☀️", "Good meowning! Did you sleep well?", "A brand new day with my favourite human! 🌸"],
    "afternoon": ["Good afternoon! Did you eat something? 🍱", "Hi hi! How is your day going, {nickname}? 💗"],
    "evening": ["Good evening, {nickname}! You did so well today. 🌙", "The day is almost done. Proud of you! ✨"],
    "night": ["It's late, {nickname}... let's sleep soon? 🌙", "Yaaawn... even kittens go to bed now. 💤"],
}


def part_of_day(t: dt.datetime):
    h = t.hour + t.minute / 60
    return "morning" if 5 <= h < 11.5 else "afternoon" if 12 <= h < 16.5 else "evening" if 17.5 <= h < 21.5 else \
        "night" if h >= 23 or h < 3 else None


FORTUNES = [
    "A tiny kindness from you will make someone's whole day.", "Something you have been waiting for is already on its way.",
    "Today is a good day to wear the thing you were saving.", "Your laugh is somebody's favourite sound.",
    "Rest is not a reward. You may have it now.", "You are closer than you think.", "An unexpected snack is in your near future.",
    "The thing you are worried about will be smaller tomorrow.", "Someone is smiling right now because of you.",
    "Say yes to the small adventure.", "Your next idea is a good one. Write it down.", "Even the moon takes nights off.",
    "You will find something you thought was lost.", "Be as gentle with yourself as you are with kittens.",
    "A good song will find you today.", "What you did yesterday was enough.", "Someone is grateful for you and forgot to say it.",
    "Slow is also a speed.", "The answer is a nap. Then the other answer will come.", "A warm drink will fix 40% of it.",
    "You are allowed to change your mind.", "Your future self says thank you.", "Look up! Something pretty is above you.",
    "Today's lucky colour is whatever you are wearing.", "A cat approves of you. This is rare and official.",
    "Small steps still leave paw prints.", "The best part of this week has not happened yet.", "You make ordinary days nicer.",
    "Trust the soft feeling, not the loud one.", "Good news likes to arrive on quiet days.",
]


def fortune(d: dt.date):
    """One per day: opening another cookie gives the same slip."""
    order = list(range(len(FORTUNES)))
    n = len(order)
    random.Random(d.toordinal() // n).shuffle(order)
    return FORTUNES[order[d.toordinal() % n]]


MOODS = [("great", "🥰", "Great"), ("good", "😊", "Good"), ("okay", "😐", "Okay"), ("tired", "😴", "Tired"), ("sad", "😢", "Sad")]
MOOD_REPLIES = {
    "great": ["Yay! Your happy makes me happy! 💖", "Then let's do a little dance! ✨"],
    "good": ["That makes my tail wiggle! 💕", "Good is good! I'm glad. 🌸"],
    "okay": ["Okay is okay. I'll sit with you. 🤍", "Some days are just soft and grey. I'm here. 🐾"],
    "tired": ["Then be slow today. I'll guard your spot. 💤", "Water, a stretch, and early sleep? 🌙"],
    "sad": ["Come here... biggest kitten hug. 🫂", "I'm right here. You don't have to be okay for me. 🤍"],
}

HINGLISH = [
    "Paani pi lo, {nickname}! 💧", "Meowww! Ek glass paani ho jaaye? 🐱", "Arey {nickname}, paani piya kya? 👀",
    "Thoda sa paani, phir kaam! 🐾", "{cat} keh rahi hai: paani pi lo na! 💗", "{interval_hi} ho gaya! Chalo, paani break! 💧",
    "Paani nahi piya toh main naraaz ho jaungi! 😾", "Hydrated raho, khush raho! 🌸",
]
