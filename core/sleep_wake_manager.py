"""Listens for Windows power, clock and app-to-app messages."""
from __future__ import annotations

from ctypes import wintypes

from PySide6.QtCore import QAbstractNativeEventFilter, QObject, QTimer, Signal

WM_TIMECHANGE = 0x001E
WM_POWERBROADCAST = 0x0218
PBT_SUSPEND, PBT_RESUMESUSPEND, PBT_RESUMEAUTOMATIC = 0x4, 0x7, 0x12


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, handler):
        super().__init__()
        self.handler = handler

    def nativeEventFilter(self, kind, message):
        if kind in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            msg = wintypes.MSG.from_address(int(message))
            self.handler(msg.message, msg.wParam)
        return False, 0


class SleepWakeManager(QObject):
    woke = Signal()
    suspending = Signal()
    clock_changed = Signal()
    show_requested = Signal()
    quit_requested = Signal()

    def __init__(self, app, instance=None, parent=None):
        super().__init__(parent)
        self.instance = instance
        # Every top-level window receives each broadcast; these timers fold them into one signal.
        self._pending = {}
        for name in ("woke", "clock_changed", "show_requested", "quit_requested"):
            t = QTimer(self, singleShot=True, interval=1500 if name == "woke" else 80)
            t.timeout.connect(getattr(self, name))
            self._pending[name] = t
        self._filter = _Filter(self.handle)
        app.installNativeEventFilter(self._filter)
        self._app = app

    def handle(self, message, wparam):
        if message == WM_POWERBROADCAST:
            if wparam in (PBT_RESUMEAUTOMATIC, PBT_RESUMESUSPEND):
                self._pending["woke"].start()
            elif wparam == PBT_SUSPEND:
                self.suspending.emit()
        elif message == WM_TIMECHANGE:
            self._pending["clock_changed"].start()
        elif self.instance and message == self.instance.msg_show:
            self._pending["show_requested"].start()
        elif self.instance and message == self.instance.msg_quit:
            self._pending["quit_requested"].start()

    def close(self):
        self._app.removeNativeEventFilter(self._filter)
