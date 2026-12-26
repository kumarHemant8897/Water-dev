"""Quiet, optional sound effects through the built-in Windows player."""
from __future__ import annotations

import array
import wave
import winsound

from utils.system_utils import data_dir, log, resource_path

REMINDER_SOUNDS = {"reminder"}


class SoundPlayer:
    """muted: callable that returns True when nothing should be audible (e.g. quiet hours)."""

    def __init__(self, settings, muted=lambda: False):
        self.settings = settings
        self.muted = muted
        self.last_played = None  # for tests / diagnostics
        self._cache = data_dir() / "sound_cache"

    def allowed(self, name) -> bool:
        s = self.settings
        if not s.get("sound.enabled") or s.get("sound.volume") <= 0 or self.muted():
            return False
        return name not in REMINDER_SOUNDS or s.get("sound.reminder_sound")

    def play(self, name) -> bool:
        if not self.allowed(name):
            return False
        try:
            winsound.PlaySound(str(self._scaled(name)),
                               winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            self.last_played = name
            return True
        except Exception:
            log.exception("Could not play %s", name)
            return False

    def stop(self):
        try:
            winsound.PlaySound(None, 0)
        except Exception:
            pass

    def _scaled(self, name):
        """winsound has no volume control, so keep volume-adjusted copies on disk."""
        vol = self.settings.get("sound.volume")
        src = resource_path("assets", "sounds", f"{name}.wav")
        custom = data_dir() / "sounds" / f"{name}.wav"  # user-supplied replacement
        if custom.exists():
            src = custom
        st = src.stat()
        out = self._cache / f"{name}-{vol}-{st.st_size}-{int(st.st_mtime)}.wav"
        if out.exists():
            return out
        self._cache.mkdir(exist_ok=True)
        for old in self._cache.glob(f"{name}-*.wav"):
            old.unlink(missing_ok=True)
        with wave.open(str(src), "rb") as r:
            params, frames = r.getparams(), r.readframes(r.getnframes())
        if params.sampwidth != 2:
            return src
        pcm = array.array("h", frames)
        k = (vol / 100) ** 1.4 * 1.6
        pcm = array.array("h", (max(-32768, min(32767, int(v * k))) for v in pcm))
        tmp = out.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as w:
            w.setparams(params)
            w.writeframes(pcm.tobytes())
        tmp.replace(out)
        return out
