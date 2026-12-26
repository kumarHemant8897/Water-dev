import ctypes

import pytest

from core.reminder_manager import GRACE_WAKE, ReminderManager
from core.settings_manager import SettingsManager, StateStore
from core.sleep_wake_manager import (PBT_RESUMEAUTOMATIC, PBT_RESUMESUSPEND, WM_POWERBROADCAST, WM_TIMECHANGE)


@pytest.fixture
def rem(qapp, clock):
    r = ReminderManager(SettingsManager(), StateStore(), clock.mono, clock.wall)
    r.start()
    r.fired = []
    r.due.connect(r.fired.append)
    yield r
    r.stop()


def test_overdue_after_sleep_fires_once(rem, clock):
    clock.advance(8 * 3600)
    for _ in range(5):
        rem.on_wake()
    assert rem.fired == []  # a short moment to settle first
    clock.advance(GRACE_WAKE)
    for _ in range(5):
        rem.check()
    assert len(rem.fired) == 1
    rem.dismiss()
    clock.advance(3000)
    rem.check()
    assert len(rem.fired) == 1


def test_short_sleep_keeps_countdown(rem, clock):
    clock.advance(1200)
    rem.on_wake()
    assert rem.fired == [] and rem.seconds_left() == pytest.approx(2400)


def test_missed_wake_event_is_still_safe(rem, clock):
    clock.advance(5 * 3600)
    rem.check()
    clock.advance(GRACE_WAKE)
    rem.check()
    rem.on_wake()
    assert len(rem.fired) == 1


@pytest.mark.parametrize("jump", [-86400, 86400, -3600, 7200])
def test_clock_changes_do_not_move_the_reminder(rem, clock, jump):
    clock.advance(600)
    clock.w += jump
    rem.check()
    assert rem.fired == [] and rem.seconds_left() == pytest.approx(3000)
    again = ReminderManager(rem.settings, StateStore(), clock.mono, clock.wall)
    assert again.seconds_left() == pytest.approx(3000, abs=2)  # the persisted time was corrected


def test_windows_broadcasts_reach_the_app_once(make_app, pump):
    app = make_app()
    woke, clock = [], []
    app.system.woke.connect(lambda: woke.append(1))
    app.system.clock_changed.connect(lambda: clock.append(1))
    hwnd = int(app.cat.winId())
    send = ctypes.windll.user32.SendMessageW
    for code in (PBT_RESUMEAUTOMATIC, PBT_RESUMESUSPEND, PBT_RESUMEAUTOMATIC):
        send(hwnd, WM_POWERBROADCAST, code, 0)
    send(hwnd, WM_TIMECHANGE, 0, 0)
    pump(3, until=lambda: woke and clock)
    pump(.3)
    assert len(woke) == 1 and len(clock) == 1
