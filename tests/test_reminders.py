import datetime as dt

import pytest

from core.reminder_manager import (DEFAULT_MESSAGES, GRACE_START, ReminderManager, fill, in_quiet_hours, pick_message)
from core.settings_manager import SettingsManager, StateStore


@pytest.fixture
def rig(qapp, clock):
    s, st = SettingsManager(), StateStore()
    r = ReminderManager(s, st, clock.mono, clock.wall)
    r.start()
    fired = []
    r.due.connect(fired.append)

    def run(seconds, step=30):
        while seconds > 0:
            clock.advance(min(step, seconds))
            seconds -= step
            r.check()
    r.run, r.fired, r.clock = run, fired, clock
    yield r
    r.stop()


@pytest.mark.parametrize("minutes", [30, 45, 60, 90])
def test_fires_at_each_interval(rig, minutes):
    rig.settings.set("reminders.interval", minutes)
    rig.run(minutes * 60 - 30)
    assert rig.fired == []
    rig.run(30)
    assert len(rig.fired) == 1


def test_default_is_sixty_minutes(rig):
    assert rig.interval == 3600


def test_no_duplicates_however_often_checked(rig):
    rig.run(3600)
    for _ in range(50):
        rig.check()
        rig.on_wake()
    assert len(rig.fired) == 1


def test_ignored_reminder_keeps_the_schedule(rig):
    rig.run(3600)
    rig.dismiss()
    rig.run(3600)
    assert len(rig.fired) == 2


def test_never_stacks_while_one_is_showing(rig):
    rig.run(3600 * 3)
    assert len(rig.fired) == 1


def test_drinking_resets_countdown_and_counts(rig):
    rig.run(3600)
    rig.run(600)
    rig.acknowledge()
    assert rig.count_today() == 1
    assert rig.seconds_left() == pytest.approx(3600)
    rig.run(3570)
    assert len(rig.fired) == 1
    rig.run(30)
    assert len(rig.fired) == 2


def test_count_starts_fresh_next_day(rig):
    rig.acknowledge()
    rig.clock.w += 86400
    assert rig.count_today() == 0
    rig.acknowledge()
    assert rig.count_today() == 1


def test_disabled_never_fires(rig):
    rig.settings.set("reminders.enabled", False)
    rig.run(3600 * 2)
    assert rig.fired == []
    rig.settings.set("reminders.enabled", True)
    assert rig.seconds_left() == pytest.approx(3600)


def test_timed_pause_then_single_reminder(rig):
    rig.run(3000)
    rig.pause(30)
    rig.run(1770)
    assert rig.fired == [] and rig.paused()
    rig.run(90)
    assert len(rig.fired) == 1 and not rig.paused()


def test_pause_until_resumed_survives_restart(rig):
    rig.pause(None)
    rig.run(3600 * 5)
    assert rig.fired == []
    again = ReminderManager(rig.settings, StateStore(), rig.clock.mono, rig.clock.wall)
    assert again.paused()
    rig.resume()
    rig.run(60)
    assert len(rig.fired) == 1


def test_quiet_hours_math(rig):
    s = rig.settings
    at = lambda h, m=0: dt.datetime(2027, 1, 5, h, m)
    assert not in_quiet_hours(s, at(23))
    s.set("quiet_hours.enabled", True)
    assert in_quiet_hours(s, at(22)) and in_quiet_hours(s, at(3)) and in_quiet_hours(s, at(7, 59))
    assert not in_quiet_hours(s, at(8)) and not in_quiet_hours(s, at(21, 59))
    s.set("quiet_hours.start", "13:00")
    s.set("quiet_hours.end", "14:00")
    assert in_quiet_hours(s, at(13, 30)) and not in_quiet_hours(s, at(23))


def test_quiet_hours_hold_then_release_one(rig):
    rig.clock.w = dt.datetime(2027, 1, 5, 21, 30).timestamp()
    rig.settings.set("quiet_hours.enabled", True)
    rig.restart_countdown()
    rig.run(int(10.4 * 3600))
    assert rig.fired == []  # 07:54
    rig.run(600)
    assert len(rig.fired) == 1  # shortly after 08:00


def test_restart_resumes_countdown(rig):
    rig.run(2400)
    rig.stop()
    rig.clock.advance(300)
    again = ReminderManager(rig.settings, StateStore(), rig.clock.mono, rig.clock.wall)
    assert again.seconds_left() == pytest.approx(900, abs=2)


def test_restart_after_long_shutdown_is_gentle_and_single(rig):
    rig.stop()
    rig.clock.w += 9 * 3600
    rig.clock.m = 40  # rebooted: the boot clock started over
    again = ReminderManager(rig.settings, StateStore(), rig.clock.mono, rig.clock.wall)
    assert again.seconds_left() == GRACE_START
    n = []
    again.due.connect(n.append)
    for _ in range(20):
        rig.clock.advance(30)
        again.check()
    assert len(n) == 1


@pytest.mark.parametrize("bad", ["soon", None, True, -5, 9e18, [1]])
def test_corrupt_schedule_is_harmless(qapp, clock, bad):
    st = StateStore()
    st.update(next_due=bad, pause_until="x", count="lots")
    r = ReminderManager(SettingsManager(), st, clock.mono, clock.wall)
    assert 0 < r.seconds_left() <= 3600
    assert r.count_today() == 0


def test_messages_personalised_and_not_repeated(qapp):
    s = SettingsManager()
    assert all("{nickname" not in pick_message(s) for _ in range(100))
    s.set("general.nickname", "Princess")
    seen, last = set(), None
    for _ in range(400):
        m = pick_message(s, last)
        assert m != last
        last = m
        seen.add(m)
    assert seen == set(DEFAULT_MESSAGES)
    assert fill("{nicknameee}! {cat} says drink some water! 💗", s) == "Princesssss! Mimi says drink some water! 💗"
    s.set("reminders.personalized", False)
    assert all("{nickname" not in pick_message(s) for _ in range(100))
    s.set("reminders.messages", ["Only this"])
    assert pick_message(s, "Only this") == "Only this"


def test_real_qtimer_fires_with_a_shortened_interval(qapp, pump):
    r = ReminderManager(SettingsManager(), StateStore(), interval_seconds=.4)
    fired = []
    r.due.connect(lambda m: (fired.append(m), r.dismiss()))
    r.start()
    pump(1.5)
    r.stop()
    assert 2 <= len(fired) <= 3
