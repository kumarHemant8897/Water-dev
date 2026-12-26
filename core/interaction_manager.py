"""What Mimi does when you play with her, and what she gets up to on her own."""
from __future__ import annotations

import random

from PySide6.QtCore import QObject, QPoint, QTimer
from PySide6.QtGui import QCursor

from core.animation_manager import ACTION, AMBIENT, IDLE
from core.companionship import TRICKS
from utils import screen_utils, system_utils

LOVE_LINES = ["Meowww! I love you! ❤️", "You are my favourite human!", "Sending you little hugs! 🐾", "You + me = purrfect 💕",
              "I'm so happy you're here!", "{nickname}, you make my tail wiggle! 💗", "Best. Human. Ever. ✨"]
PET_LINES = ["Hehe! That feels nice! ❤️", "Purrrrr... more please! 💕", "Right behind the ears... perfect! 🐾"]
TREAT_LINES = ["Nom nom nom! 🐟", "For me?! Thank you! 💖", "Yummy! You spoil me!"]
PLAY_LINES = ["Got it! Got it! 🧶", "Wheee! Again, again!", "Did you see that? ✨"]
WATER_LINES = ["Slurp slurp! Your turn! 💧", "Ahh, so refreshing! 💙"]
SLEEP_LINES = ["Nighty night... 💤", "Just a little catnap... 😴"]
WAKE_LINES = ["Good meowning! ☀️", "*yaaawn* I'm up! 🐾"]
SLEEPY_CLICK = ["Mrrp... five more minutes... 💤", "Purrr... zzz... 💗"]


class InteractionManager(QObject):
    """Turns user actions into animation + particles + words + sound."""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app

    def say(self, lines, seconds=3.4):
        if not self.app.settings.get("general.nickname"):
            lines = [x for x in lines if "{nickname" not in x]
        self.app.say(random.choice(lines), seconds)

    def _act(self, state, kind, lines, sound, particles, on_done=None, delay=0, loops=1):
        a = self.app
        if a.reminder_active():
            return False
        a.extras.stop_game(quiet=True)
        a.wake(silent=True)
        a.brain.halt()
        if not a.anim.play(state, ACTION, on_done, loops, flip=a.cat.face_left() if state == "drinking" else False):
            return False
        a.pet.record(kind)
        if lines:
            self.say(lines)
        a.sounds.play(sound)
        if particles:
            QTimer.singleShot(delay, a.cat, lambda: a.anim.state == state and a.cat.emit(*particles))
        return True

    def pet(self):
        return self._act("petting", "pet", PET_LINES, "purr", ("heart", 7), delay=250)

    def treat(self):
        return self._act("eating", "treat", TREAT_LINES, "treat", ("star", 6), self.happy, delay=2300)

    def play(self):
        return self._act("playing", "play", PLAY_LINES, "mew", ("star", 5), delay=700)

    def give_water(self):
        return self._act("drinking", "water", WATER_LINES, "drink", None)

    def happy(self):
        a = self.app
        if a.anim.play("happy", ACTION):
            a.cat.emit("heart", 7)
        if a.extras.friend:
            a.extras.friend.cheer()

    def click(self):
        """Immediate blink; affection follows once we know it was not a double click."""
        a = self.app
        if a.pet.asleep or a.reminder_active():
            return
        a.brain.halt()
        a.anim.play("react", ACTION)

    def click_settled(self):
        a = self.app
        if a.reminder_active():
            return
        if a.pet.asleep:
            a.pet.record("click")
            a.cat.emit("heart", 3)
            return self.say(SLEEPY_CLICK)
        self._act("love", "click", LOVE_LINES, "mew", ("heart", 8), delay=200)

    def sleep(self):
        if self.app.reminder_active():
            return
        self.say(SLEEP_LINES, 2.5)
        self.app.settings.set("animations.sleep_mode", True)

    def wake(self):
        self.app.wake()  # first, so she yawns and stretches; the setting alone wakes her silently
        self.app.settings.set("animations.sleep_mode", False)


class Brain(QObject):
    """Occasional, polite, autonomous behaviour."""

    GAPS = {1: (50, 110), 2: (22, 55), 3: (9, 24)}  # seconds between ideas, by frequency
    ROAM = 1.1  # how far from home she strolls, in cat sizes
    TICK = 500

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self._next = 0.0
        self._look_ok = 0.0
        self._nap_until = 0.0
        self._pose_at = 0.0
        self._cursor = QPoint()
        self.walk_target = None
        self._x = 0.0
        self._last = 0.0
        self._tick = QTimer(self, interval=self.TICK)
        self._tick.timeout.connect(self.think)
        self._step = QTimer(self, interval=25)
        self._step.timeout.connect(self._walk_step)

    def start(self):
        self._plan()
        self._tick.start()

    def stop(self):
        self.halt()
        self._tick.stop()

    def _plan(self):
        lo, hi = self.GAPS[self.app.settings.get("animations.frequency")]
        self._next = system_utils.monotonic() + random.uniform(lo, hi)

    def think(self):
        a, now = self.app, system_utils.monotonic()
        if a.pet.asleep:
            if self._nap_until and now >= self._nap_until and not a.should_sleep():
                self._nap_until = 0
                a.wake(silent=True)
                self._plan()
            elif now >= self._pose_at:  # change sleeping position now and then
                self._pose_at = now + random.uniform(120, 300)
                a.anim.set_base("sleeping" if a.anim.base == "sleeping_loaf" else "sleeping_loaf")
            return
        if a.anim.priority != IDLE or a.busy():
            return
        if self._react_to_cursor(now):
            return
        if now >= self._next:
            self._plan()
            if a.settings.get("animations.random_movement"):
                self.do(self._choose())

    def _choose(self):
        reduced = self.app.settings.get("animations.reduced")
        ideas = {"look": 30, "groom": 14, "stretch": 12, "yawn": 6}
        if not reduced:
            ideas.update(walk=28, happy=6, nap=6)
            for trick, level in TRICKS.items():
                if self.app.extras.friendship.level >= level:
                    ideas[trick] = 7
        return random.choices(list(ideas), list(ideas.values()))[0]

    def do(self, idea) -> bool:
        a = self.app
        if idea == "look":
            return a.anim.play(random.choice(["look_left", "look_right", "look_up"]), AMBIENT)
        if idea in TRICKS:
            return a.anim.play(idea, AMBIENT)
        if idea == "groom":
            return a.anim.play("grooming", AMBIENT)
        if idea == "stretch":
            return a.anim.play("stretching", AMBIENT, flip=a.cat.face_left())
        if idea == "yawn":
            return a.anim.play("yawning", AMBIENT)
        if idea == "happy":
            return a.anim.play("happy", AMBIENT)
        if idea == "nap":
            self._nap_until = system_utils.monotonic() + random.uniform(120, 420)
            a.fall_asleep()
            return True
        return self.walk()

    def _react_to_cursor(self, now):
        a = self.app
        pos = QCursor.pos()
        moved = (pos - self._cursor).manhattanLength() > 24
        self._cursor = pos
        if not moved or now < self._look_ok or not a.settings.get("animations.follow_cursor"):
            return False
        size = a.cat.size_px
        head = a.cat.feet - QPoint(0, int(size * .6))
        d = pos - head
        if max(abs(d.x()), abs(d.y())) > size * 2.1 or max(abs(d.x()), abs(d.y())) < size * .35:
            return False
        self._look_ok = now + random.uniform(7, 14)
        state = "look_up" if d.y() < -abs(d.x()) else "look_right" if d.x() > 0 else "look_left"
        return a.anim.play(state, AMBIENT)

    # -- walking ----------------------------------------------------------
    def walk(self, target_x=None, priority=AMBIENT, pace=1.0) -> bool:
        a = self.app
        size, feet, home = a.cat.size_px, a.cat.feet, a.home
        if target_x is None:
            reach = int(size * self.ROAM)
            options = []
            for x in (home.x() - reach, home.x(), home.x() + reach):
                x += random.randint(-size // 5, size // 5)
                x = screen_utils.clamp_feet(QPoint(x, feet.y()), size).x()
                cur = QCursor.pos()
                lo, hi = sorted((x, feet.x()))
                in_way = abs(cur.y() - (feet.y() - size // 2)) < size and lo - size * .7 < cur.x() < hi + size * .7
                if abs(x - feet.x()) > size * .45 and not in_way:  # never stroll under the user's cursor
                    options.append(x)
            if not options:
                return a.anim.play("look_up", AMBIENT)
            target_x = random.choice(options)
        if not a.anim.play("walking", priority, flip=target_x < feet.x(), rate=pace):
            return False
        self.walk_target, self._pace = target_x, pace
        self._x, self._last = float(feet.x()), a.anim.clock()
        self._step.start()
        return True

    def _walk_step(self):
        a = self.app
        if a.anim.state != "walking":
            return self._end_walk()
        now = a.anim.clock()
        dt, self._last = min(.1, now - self._last), now
        speed = a.cat.size_px * .21 * self._pace  # matches the paws, so they do not slide
        d = self.walk_target - self._x
        if abs(d) <= speed * dt:
            a.cat.move_feet(QPoint(int(self.walk_target), a.cat.feet.y()))
            self._end_walk()
            return a.anim.release("walking")
        self._x += speed * dt * (1 if d > 0 else -1)
        a.cat.move_feet(QPoint(round(self._x), a.cat.feet.y()))

    def _end_walk(self):
        self._step.stop()
        self.walk_target = None

    def halt(self):
        self._end_walk()
        self.app.anim.release("walking")
