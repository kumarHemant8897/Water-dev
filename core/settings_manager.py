"""Validated user preferences plus a small runtime state file, both saved atomically as JSON."""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal

from utils.system_utils import data_dir, log, resource_path

INTERVALS = (30, 45, 60, 90)
_RANGES = {"general.cat_size": (110, 320), "general.opacity": (30, 100), "animations.frequency": (1, 3), "sound.volume": (0, 100)}
_CHOICES = {"reminders.language": ("english", "hinglish", "both"), "companions.season": ("auto", "off", "snow", "petals", "leaves"),
            "companions.outfit": ("none", "ribbon", "glasses", "flower_crown", "scarf", "headphones", "party_hat", "santa_hat", "crown")}
_TEXT_MAX = {"general.cat_name": 24, "general.nickname": 24}


def write_json(path: Path, data):
    """Write-then-replace, so a crash or power cut never leaves half a file."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        log.warning("%s is unreadable; keeping a copy and starting fresh", path.name)
        try:
            os.replace(path, path.with_suffix(".broken.json"))
        except OSError:
            pass
        return {}


class SettingsManager(QObject):
    changed = Signal(str, object)  # "section.key", value
    was_reset = Signal()

    def __init__(self, folder: Path | None = None, parent=None):
        super().__init__(parent)
        self.path = (folder or data_dir()) / "settings.json"
        self.defaults = json.loads(resource_path("config", "default_settings.json").read_text(encoding="utf-8"))
        self._data = copy.deepcopy(self.defaults)
        stored = read_json(self.path)
        for sec, vals in stored.items():
            if sec in self._data and isinstance(vals, dict):
                for k, v in vals.items():
                    if k in self._data[sec]:
                        self._data[sec][k] = self._clean(f"{sec}.{k}", v)
        self._timer = QTimer(self, singleShot=True, interval=400)
        self._timer.timeout.connect(self.save)

    def _default(self, key):
        s, k = key.split(".")
        return copy.deepcopy(self.defaults[s][k])

    def _clean(self, key, v):
        d = self._default(key)
        if isinstance(d, bool):
            return v if isinstance(v, bool) else d
        if isinstance(d, int):
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
                return d
            if key == "reminders.interval":
                return int(v) if v in INTERVALS else d
            lo, hi = _RANGES[key]
            return int(max(lo, min(hi, v)))
        if isinstance(d, list):
            if not isinstance(v, list):
                return d
            return [m.strip()[:160] for m in v if isinstance(m, str) and m.strip()][:60]
        if not isinstance(v, str):
            return d
        if key in _CHOICES:
            return v if v in _CHOICES[key] else d
        if key.startswith("quiet_hours."):
            return v if re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v) else d
        v = " ".join(v.split())[:_TEXT_MAX[key]]
        return v or d

    def get(self, key):
        s, k = key.split(".")
        return copy.copy(self._data[s][k])

    def set(self, key, value):
        s, k = key.split(".")
        value = self._clean(key, value)
        if self._data[s][k] == value:
            return
        self._data[s][k] = value
        self._timer.start()
        self.changed.emit(key, value)

    def reset(self):
        """Defaults for everything except the fact that the welcome screen was seen."""
        seen = self.get("general.welcomed")
        for s, vals in self.defaults.items():
            for k in vals:
                if f"{s}.{k}" != "general.welcomed":
                    self.set(f"{s}.{k}", self._default(f"{s}.{k}"))
        self._data["general"]["welcomed"] = seen
        self.save()
        self.was_reset.emit()

    def save(self):
        self._timer.stop()
        try:
            write_json(self.path, self._data)
        except OSError:
            log.exception("Could not save settings")


class StateStore:
    """Things Mimi remembers that are not preferences: position, schedule, today's count."""

    def __init__(self, folder: Path | None = None):
        self.path = (folder or data_dir()) / "state.json"
        self.data = read_json(self.path)

    def get(self, key, default=None, kind=None):
        v = self.data.get(key, default)
        if kind and (isinstance(v, bool) or not isinstance(v, kind)):
            return default
        return v

    def update(self, **kw):
        if all(self.data.get(k, ...) == v for k, v in kw.items()):
            return
        self.data.update(kw)
        try:
            write_json(self.path, self.data)
        except OSError:
            log.exception("Could not save state")
