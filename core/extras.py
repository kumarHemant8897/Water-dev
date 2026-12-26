"""Everything that arrived with version 1.1, kept beside the core so that reminders stay simple."""
from __future__ import annotations

import datetime as dt
import random
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QTimer
from PySide6.QtGui import QCursor

from core import companionship as co
from core.animation_manager import ACTION, IDLE
from core.friend import Friend
from core.keepsakes import Keepsakes
from ui.little_windows import (BreathCircle, HomeCorner, Laser, LetterWindow, MoodCard, PhotoCard, TodoNote, YarnBall)
from utils import screen_utils, system_utils
from utils.sound_utils import play_file, stop_file

TALK_GAP = 8 * 60  # never speaks up unprompted more often than this


class Extras(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app, self.s, self.store = app, app.settings, app.store
        self.keepsakes = Keepsakes()
        self.friendship = co.Friendship(self.store)
        self.helpers = co.HelperReminders(self.store)
        self.focus = co.FocusTimer()
        self.letters, self.photo, self.todo = LetterWindow(), PhotoCard(), TodoNote(self.store)
        self.mood, self.breath = MoodCard(self.store), BreathCircle()
        self.laser, self.yarn, self.home = Laser(), YarnBall(), HomeCorner()
        self.windows = [self.letters, self.photo, self.todo, self.mood, self.breath, self.laser, self.yarn, self.home]
        self.friend = None
        self.game = None  # "yarn" or "laser"
        self._throws = 0
        self._chasing = False
        now = system_utils.monotonic()
        self._spoke = now - TALK_GAP + 40
        self._next_note = now + random.uniform(50, 100) * 60
        self._new_gift = False

        self.helpers.blocked = app.reminders.blocked
        self.helpers.busy = lambda: app.reminder_active() or not app.running
        self.helpers.due.connect(app.helper_due)
        self.focus.finished.connect(self._focus_done)
        self.focus.changed.connect(app.tray.refresh)
        self.friendship.level_up.connect(self._level_up)
        app.pet.recorded.connect(self.friendship.add)
        app.pet.changed.connect(lambda: self.friend and self.friend.cat.isVisible() and self.friend.think())
        self.letters.opened.connect(self._letter_opened)
        self.mood.picked.connect(self._mood_picked)
        self.breath.finished.connect(self._breath_done)
        self.yarn.thrown.connect(lambda: setattr(self, "_chasing", True))
        self.keepsakes.changed.connect(self.dress)
        self._chase = QTimer(self, interval=140)
        self._chase.timeout.connect(self._chase_step)
        self._game_end = QTimer(self, singleShot=True)
        self._game_end.timeout.connect(self.stop_game)
        self._auto_throw = QTimer(self, singleShot=True, interval=6000)
        self._auto_throw.timeout.connect(self._throw_for_her)

    # -- life cycle -------------------------------------------------------
    def unpack_gift(self):
        folders = [system_utils.data_dir()]
        if system_utils.is_frozen():
            folders.append(Path(sys.executable).parent)
        self._new_gift = self.keepsakes.unpack_new(folders)

    def begin(self):
        self.friendship.add("visit")
        self.dress()
        self.arrange()
        if self._new_gift:
            QTimer.singleShot(7000, self, self.announce_gift)

    def announce_gift(self):
        self._new_gift = False
        who = self.keepsakes.from_name
        a = self.app
        a.anim.play("love", ACTION)
        a.cat.emit("heart", 12)
        a.say(f"Psst... {who or 'someone who loves you'} hid little surprises inside me! 💌", 9)
        self._spoke = system_utils.monotonic()

    def close(self):
        for t in (self._chase, self._game_end, self._auto_throw):
            t.stop()
        self.focus.blockSignals(True)
        self.focus.stop()
        stop_file()
        if self.friend:
            self.friend.close()
            self.friend = None
        for w in self.windows:
            w.blockSignals(True)
            w.hide()

    def today(self):
        return dt.date.fromtimestamp(system_utils.wall())

    # -- how she looks ----------------------------------------------------
    def celebrating(self):
        c = self.keepsakes.countdown(self.today())
        return bool(self.keepsakes.days_on(self.today())) or bool(c and c[1] == 0)

    def outfit(self):
        if self.celebrating():
            return "party_hat"
        fest = co.festive_outfit(self.today()) if self.s.get("companions.festive") else None
        mine = self.s.get("companions.outfit")
        if mine != "none" and self.friendship.unlocked(mine):
            return mine
        return fest or "none"

    def dress(self):
        self.app.cat.set_outfit(self.outfit())

    def arrange(self):
        """Home corner and friend follow Mimi's home, size and visibility."""
        a, s = self.app, self.s
        shown = a.cat.isVisible() and not a.peeking()
        items = [k for k in ("post", "cushion") if s.get(f"companions.{k}")]
        if s.get("companions.festive") and co.is_diwali(self.today()):
            items.append("diya")
        if not shown or a.cat.dragging:
            self.home.hide()
        else:
            side = 1 if a.home.x() < screen_utils.screen_area(a.home).center().x() else -1
            self.home.arrange(items, a.home, a.cat.size_px, -side, s.get("general.always_on_top"), s.get("general.opacity") / 100)
        if s.get("companions.friend") and shown:
            if not self.friend:
                self.friend = Friend(a, self)
            self.friend.show()
        elif self.friend:
            self.friend.hide()
            if not s.get("companions.friend"):
                self.friend.close()
                self.friend = None
        a.cat.raise_()

    def setting(self, key):
        if key.startswith("companions.") or key in ("general.cat_size", "general.opacity", "general.always_on_top"):
            if self.friend and key.startswith("general."):
                self.friend.refresh()
            self.dress()
            self.arrange()
        elif key == "animations.reduced" and self.friend:
            self.friend.anim.reduced = self.s.get(key)

    # -- speaking up now and then ----------------------------------------
    def house(self):
        """Every half minute."""
        a = self.app
        self.helpers.check()
        self.dress()
        if not a.cat.isVisible() or a.pet.asleep or a.reminders.quiet():
            return
        self._weather()
        if a.busy() or self.game or self.focus.phase or a.anim.priority != IDLE:
            return
        now = system_utils.monotonic()
        if now - self._spoke < TALK_GAP or system_utils.idle_seconds() > 120:
            return
        if self._special() or self._greet() or self._own_accord(now):
            self._spoke = now

    def _once(self, key) -> bool:
        """True the first time today."""
        said, day = self.store.get("said", {}, dict), self.today().isoformat()
        if said.get(key) == day:
            return False
        self.store.update(said={**{k: v for k, v in said.items() if v == day}, key: day})
        return True

    def _special(self):
        for d in self.keepsakes.days_on(self.today()):
            if self._once("day:" + d["name"]):
                self.celebrate(d["message"] or f"It's a special day: {d['name']}! 🎉")
                return True
        c = self.keepsakes.countdown(self.today())
        if c and c[1] == 0 and self._once("countdown:" + c[0]):
            self.celebrate(self.countdown_text())
            return True
        return False

    def celebrate(self, text):
        a = self.app
        self.dress()
        a.anim.play("happy", ACTION, loops=2)
        a.cat.emit("confetti", 26)
        a.say(text, 16)
        a.sounds.play("yay")
        if self.friend:
            self.friend.cheer()

    def countdown_text(self):
        c = self.keepsakes.countdown(self.today())
        if not c:
            return ""
        return f"The day is here: {c[0]}! 🎉" if c[1] == 0 else f"{c[1]} day{'s' if c[1] != 1 else ''} until {c[0]} 💞"

    def _greet(self):
        if not self.s.get("talk.greetings"):
            return False
        part = co.part_of_day(dt.datetime.fromtimestamp(system_utils.wall()))
        if part and self._once(part):
            a = self.app
            a.anim.play("yawning" if part == "night" else "love", ACTION)
            a.interactions.say(co.GREETINGS[part], 6)
            return True
        c = self.countdown_text()
        if c and self._once("counting"):
            self.app.say(c, 7)
            return True
        return False

    def _own_accord(self, now):
        if now < self._next_note:
            return False
        self._next_note = now + random.uniform(90, 200) * 60
        if self.s.get("talk.photos") and self.keepsakes.photos() and self._once("photo"):
            return self.show_photo()
        return bool(self.s.get("talk.love_notes")) and self.love_note()

    def _weather(self):
        kind = co.season(self.today(), self.s.get("companions.season"))
        if kind and not self.s.get("animations.reduced") and random.random() < .5:
            self.app.cat.emit(kind, 5)

    # -- keepsakes --------------------------------------------------------
    def love_note(self):
        notes = self.keepsakes.all("notes")
        if not notes or self.app.reminder_active():
            return False
        read = [n for n in self.store.get("notes_read", [], list) if n in notes]
        left = [n for n in notes if n not in read]
        if not left:
            left, read = [n for n in notes if n != read[-1]] or notes, read[-1:]
        note = random.choice(left)
        self.store.update(notes_read=read + [note])
        a, who = self.app, self.keepsakes.from_name
        a.wake(silent=True)
        a.brain.halt()
        a.anim.play("love", ACTION, loops=2)
        a.cat.emit("heart", 9)
        a.say(f"💌 {note}" + (f"\n~ {who}" if who else ""), 11)
        a.sounds.play("mew")
        return True

    def open_letters(self):
        seen = self.store.get("letters_read", [], list)
        self.letters.show_all(self.keepsakes.all("envelopes"), seen, self.keepsakes.from_name, self.app.cat)

    def _letter_opened(self, title):
        seen = self.store.get("letters_read", [], list)
        if title not in seen:
            self.store.update(letters_read=(seen + [title])[-60:])
        if self.app.anim.play("love", ACTION):
            self.app.cat.emit("heart", 6)

    def show_photo(self):
        photos = self.keepsakes.photos()
        if not photos or self.app.reminder_active():
            return False
        last = self.store.get("last_photo")
        path, caption = random.choice([p for p in photos if p[0].name != last] or photos)
        if not self.photo.show_photo(path, caption, self.app.cat):
            return False
        self.store.update(last_photo=path.name)
        self.app.brain.halt()
        self.app.anim.play("love", ACTION, loops=2)
        return True

    def play_voice(self):
        f = self.keepsakes.voice()
        if f and play_file(f):
            self.app.anim.play("love", ACTION, loops=3)
            self.app.cat.emit("heart", 8)

    # -- little things ----------------------------------------------------
    def fortune(self):
        a = self.app
        if a.interactions._act("eating", "treat", None, "treat", None):
            text = co.fortune(self.today())
            QTimer.singleShot(1500, self, lambda: not a.reminder_active() and a.say(f"🥠 {text}", 8))

    def _mood_picked(self, key):
        a = self.app
        self.store.update(moods=(self.store.get("moods", [], list) + [[self.today().isoformat(), key]])[-60:])
        a.wake(silent=True)
        a.anim.play("happy" if key in ("great", "good") else "love", ACTION, loops=1 if key in ("great", "good") else 2)
        a.cat.emit("heart", 8)
        a.interactions.say(co.MOOD_REPLIES[key], 7)
        if key == "sad" and any("sad" in e["title"].lower() for e in self.keepsakes.all("envelopes")):
            QTimer.singleShot(7600, self, lambda: not a.reminder_active() and a.say("There's a letter for days like this... 💌", 6))

    def breathe(self):
        a = self.app
        if a.reminder_active() or self.breath.isVisible():
            return
        self.stop_game()
        a.wake(silent=True)
        a.brain.halt()
        a.bubble.dismiss()
        if a.anim.play("meditating", ACTION):
            self.breath.start(a.cat)

    def _breath_done(self, whole):
        self.app.anim.release("meditating")
        if whole:
            self.app.say("That was lovely. Feel a little softer? 🌸", 5)

    def start_focus(self, minutes):
        a = self.app
        self.stop_game()
        self.focus.start(minutes)
        a.say(f"{minutes} minutes of focus. I'll nap and stay quiet! 📚", 4)
        a.sync_sleep()

    def stop_focus(self):
        self.focus.stop()
        self.app.sync_sleep()
        self.app.reminders.check()

    def _focus_done(self, phase):
        a = self.app
        a.sync_sleep()
        a.reminders.check()
        if phase == "focus":
            self.focus.start(5, "break")
            if a.cat.isVisible() and not a.pet.asleep:
                a.anim.play("happy", ACTION, loops=2)
                a.cat.emit("confetti", 20)
            a.say("You did it! Five minutes of break now. 🎉", 9)
            a.sounds.play("yay")
        else:
            a.say("Break's over. Another round, or enough for today? 🐾", 7)
            a.sounds.play("mew")

    def _level_up(self, level):
        news = self.friendship.news(level)

        def tell():
            a = self.app
            if a.reminder_active() or not a.cat.isVisible():
                return
            a.cat.emit("confetti", 16)
            a.say(f"We're {co.TITLES[level - 1].lower()} now! 💞" + (f"\nNew: {', '.join(news)}." if news else ""), 8)
        QTimer.singleShot(4500, self, tell)

    # -- games ------------------------------------------------------------
    def _start_game(self, name, seconds):
        a = self.app
        if a.reminder_active():
            return False
        self.stop_game()
        a.wake(silent=True)
        a.brain.halt()
        a.pet.record("game")
        self.game = name
        self._game_end.start(int(seconds * 1000))
        self._chase.start()
        return True

    def throw_yarn(self):
        if self._start_game("yarn", 90):
            self._throws = 3
            self.app.say("Grab the yarn and throw it! 🧶", 4)
            self._new_ball()

    def _new_ball(self):
        a = self.app
        area = screen_utils.screen_area(a.cat.feet)
        side = -1 if a.cat.feet.x() > area.center().x() else 1
        self._chasing = False
        self.yarn.place(a.cat.feet.x() + side * a.cat.size_px * .6, a.cat.feet.y(), a.cat.size_px, area)
        self._auto_throw.start()

    def _throw_for_her(self):
        if self.game == "yarn" and not self._chasing and not self.yarn.held:
            side = -1 if self.app.cat.feet.x() > self.yarn.area.center().x() else 1
            self.yarn.throw(side * random.uniform(260, 620), -random.uniform(300, 700))

    def play_laser(self):
        if self._start_game("laser", 40):
            self.laser.show()
            self.app.say("What is THAT?! 🔴", 3)

    def _chase_step(self):
        a = self.app
        if a.reminder_active() or not a.cat.isVisible() or a.cat.dragging:
            return self.stop_game(quiet=True)
        if a.anim.state not in ("idle", "walking", "react"):
            return
        size, x = a.cat.size_px, a.cat.feet.x()
        if self.game == "laser":
            target = QCursor.pos().x()
        elif self._chasing:
            target = self.yarn.x
        else:
            return
        target = screen_utils.clamp_feet(QPoint(int(target), a.cat.feet.y()), size, [screen_utils.screen_area(a.cat.feet)]).x()
        if abs(target - x) > size * .34:
            if a.brain.walk_target is None or abs(a.brain.walk_target - target) > size * .2:
                a.brain.walk(target, priority=ACTION, pace=2.4)
        elif self.game == "laser":
            a.brain.halt()
            a.anim.play("react" if random.random() < .5 else "happy", ACTION)
        elif not self.yarn.moving():
            a.brain.halt()
            self._chasing = False
            self.yarn.hide()
            self._throws -= 1
            a.anim.play("playing", ACTION, self._caught)
            a.sounds.play("mew")

    def _caught(self):
        if self.game != "yarn":
            return
        self.app.cat.emit("star", 6)
        if self._throws > 0:
            self.app.say("Got it! Again! 🧶", 2.5)
            self._new_ball()
        else:
            self.app.say("Best. Game. Ever. ✨", 3)
            self.stop_game()

    def stop_game(self, quiet=False):
        if not self.game:
            return
        self.game = None
        for t in (self._chase, self._game_end, self._auto_throw):
            t.stop()
        self.laser.hide()
        self.yarn.hide()
        a = self.app
        a.brain.halt()
        if not quiet and abs(a.cat.feet.x() - a.home.x()) > 6:
            a.brain.walk(a.home.x(), pace=1.3)
