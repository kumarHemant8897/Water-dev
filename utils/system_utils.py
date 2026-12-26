"""Paths, clocks, logging and single-instance plumbing (Windows)."""
from __future__ import annotations

import ctypes
import hashlib
import logging
import logging.handlers
import os
import sys
import time
from ctypes import wintypes
from pathlib import Path

APP_NAME = "Mimi"
VERSION = "1.1.0"
RELEASES_URL = "https://github.com/kumarHemant8897/Water-dev/releases"
log = logging.getLogger("mimi")

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_k32.GetTickCount64.restype = ctypes.c_ulonglong
_k32.CreateMutexW.restype = wintypes.HANDLE
_k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_u32.RegisterWindowMessageW.argtypes = [wintypes.LPCWSTR]
_u32.RegisterWindowMessageW.restype = wintypes.UINT
_u32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
HWND_BROADCAST = 0xFFFF


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_path(*parts) -> Path:
    base = Path(getattr(sys, "_MEIPASS", "")) if is_frozen() else Path(__file__).resolve().parent.parent
    return base.joinpath(*parts)


def data_dir() -> Path:
    """Per-user data folder. MIMI_DATA_DIR overrides it (used by tests)."""
    override = os.environ.get("MIMI_DATA_DIR")
    base = Path(override) if override else Path(os.environ.get("APPDATA", str(Path.home()))) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def monotonic() -> float:
    """Seconds since boot. Counts sleep/hibernation and ignores wall-clock changes."""
    return _k32.GetTickCount64() / 1000.0


def wall() -> float:
    return time.time()


class _LastInput(ctypes.Structure):
    _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]


def idle_seconds() -> float:
    """How long the keyboard and mouse have been untouched."""
    info = _LastInput(ctypes.sizeof(_LastInput), 0)
    if not _u32.GetLastInputInfo(ctypes.byref(info)):
        return 0.0
    return ((_k32.GetTickCount64() - info.time) & 0xFFFFFFFF) / 1000.0


def fullscreen_app_running() -> bool:
    state = ctypes.c_int()
    try:
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0:
            return state.value in (2, 3, 4)  # busy, full-screen game, presentation
    except OSError:
        pass
    return False


def setup_logging():
    h = logging.handlers.RotatingFileHandler(data_dir() / "mimi.log", maxBytes=256_000, backupCount=1, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)

    def hook(tp, val, tb):
        if issubclass(tp, KeyboardInterrupt):
            return sys.__excepthook__(tp, val, tb)
        log.error("Unhandled exception", exc_info=(tp, val, tb))
    sys.excepthook = hook


def _instance_key() -> str:
    key = "MimiDesktopCompanion"
    override = os.environ.get("MIMI_DATA_DIR")
    if override:
        key += "-" + hashlib.sha1(os.path.abspath(override).lower().encode()).hexdigest()[:8]
    return key


class SingleInstance:
    """A named mutex guards against duplicates; registered messages talk to the running copy."""

    def __init__(self):
        self.key = _instance_key()
        self.msg_show = _u32.RegisterWindowMessageW(self.key + ".show")
        self.msg_quit = _u32.RegisterWindowMessageW(self.key + ".quit")
        self._handle = None

    def acquire(self) -> bool:
        ctypes.set_last_error(0)
        h = _k32.CreateMutexW(None, False, "Local\\" + self.key)
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            _k32.CloseHandle(h)
            return False
        self._handle = h
        return True

    def release(self):
        if self._handle:
            _k32.CloseHandle(self._handle)
            self._handle = None

    def send_show(self):
        _u32.PostMessageW(HWND_BROADCAST, self.msg_show, 0, 0)

    def send_quit(self):
        _u32.PostMessageW(HWND_BROADCAST, self.msg_quit, 0, 0)
