"""Mimi's mood and memory of recent attention."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from utils import system_utils


class PetStateManager(QObject):
    changed = Signal()
    recorded = Signal(str)

    MOODS = {"pet": "Loved ❤️", "treat": "Yummy happy 🐟", "play": "Playful 🧶", "game": "Playful 🧶", "water": "Refreshed 💧",
             "drank": "So proud 💖", "click": "Happy ❤️", "drag": "Adventurous ✨"}
    LABELS = {"pet": "cuddles", "treat": "a treat", "play": "playtime", "game": "a game", "water": "sharing water", "drank": "a sip together",
              "click": "a little hello", "drag": "a ride"}

    def __init__(self, store, wall=system_utils.wall, parent=None):
        super().__init__(parent)
        self.store, self.wall = store, wall
        self.asleep = False
        self.thirsty = False

    def record(self, kind):
        self.store.update(last_kind=kind, last_time=round(self.wall()))
        self.changed.emit()
        self.recorded.emit(kind)

    def set_asleep(self, on):
        if self.asleep != on:
            self.asleep = on
            self.changed.emit()

    def _age(self):
        t = self.store.get("last_time", None, (int, float))
        return None if t is None else max(0, self.wall() - t)

    def mood(self) -> str:
        if self.asleep:
            return "Sleepy 💤"
        if self.thirsty:
            return "Thinking of water 💧"
        age = self._age()
        if age is not None and age < 15 * 60:
            return self.MOODS.get(self.store.get("last_kind"), "Happy ❤️")
        if age is not None and age < 3 * 3600:
            return "Happy ❤️"
        return "Would love a cuddle 🥺"

    def last_interaction(self) -> str:
        age = self._age()
        if age is None:
            return "Not yet, say hi!"
        what = self.LABELS.get(self.store.get("last_kind"), "a hello").capitalize()
        if age < 90:
            return f"{what}, just now"
        if age < 5400:
            return f"{what}, {round(age / 60)} min ago"
        if age < 86400:
            return f"{what}, {round(age / 3600)} h ago"
        return f"{what}, a while ago"
