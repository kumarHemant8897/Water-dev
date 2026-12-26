"""Drives the real application windows on the real desktop."""
import ctypes
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest

from core.animation_manager import ACTION, AMBIENT, REMINDER, AnimationLibrary, AnimationManager
from utils import screen_utils
from utils.system_utils import resource_path

ROOT = Path(__file__).resolve().parent.parent
user32 = ctypes.windll.user32
user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
STATES = json.loads(resource_path("assets", "cat", "manifest.json").read_text())


def body(app):
    c = app.cat
    return c.mapFromGlobal(c.feet - QPoint(0, int(c.size_px * .35)))


# 1. transparent window -----------------------------------------------------
def test_window_is_transparent_frameless_and_never_takes_focus(make_app, pump):
    app = make_app()
    pump(.3)
    c = app.cat
    assert c.isVisible() and c.testAttribute(Qt.WA_TranslucentBackground)
    ex = user32.GetWindowLongW(int(c.winId()), -20) & 0xFFFFFFFF
    assert ex & 0x80000, "layered"
    assert ex & 0x8, "topmost"
    assert ex & 0x08000000, "no-activate"
    assert ex & 0x80, "tool window: no taskbar button"
    assert not user32.GetWindowLongW(int(c.winId()), -16) & 0xC00000, "no caption"
    img = c.grab().toImage()
    assert img.pixelColor(2, 2).alpha() == 0
    b = body(app) * c.devicePixelRatioF()
    assert img.pixelColor(b).alpha() == 255
    assert user32.GetForegroundWindow() != int(c.winId())


def test_always_on_top_can_be_switched_off(make_app, pump):
    app = make_app()
    app.settings.set("general.always_on_top", False)
    pump(.1)
    assert app.cat.isVisible()
    assert not user32.GetWindowLongW(int(app.cat.winId()), -20) & 0x8


# 2 + 3. dragging and position ----------------------------------------------
def drag(app, pump, dx, dy):
    c, p = app.cat, body(app)
    start = c.mapToGlobal(p)
    QTest.mousePress(c, Qt.LeftButton, pos=p)
    for i in range(1, 6):
        QTest.mouseMove(c, c.mapFromGlobal(start + QPoint(dx * i // 5, dy * i // 5)))
        pump(.02)
    state = app.anim.state
    QTest.mouseRelease(c, Qt.LeftButton, pos=c.mapFromGlobal(start + QPoint(dx, dy)))
    return state


def test_drag_and_remember_position(make_app, pump):
    app = make_app()
    before = QPoint(app.cat.feet)
    assert drag(app, pump, -200, -150) == "dragged"
    assert app.anim.state == "idle"
    assert (app.cat.feet - before - QPoint(-200, -150)).manhattanLength() <= 4
    where = QPoint(app.cat.feet)
    app.shutdown()
    again = make_app()
    assert again.cat.feet == where


def test_position_can_be_forgotten(make_app, pump):
    app = make_app()
    drag(app, pump, -200, -100)
    app.settings.set("general.remember_position", False)
    app.shutdown()
    again = make_app()
    assert again.cat.feet == screen_utils.clamp_feet(screen_utils.default_feet(190), 190)


def test_clamping_across_monitors():
    left, main = QRect(-1920, 0, 1920, 1040), QRect(0, 0, 1536, 816)
    f = lambda x, y: screen_utils.clamp_feet(QPoint(x, y), 200, [main, left])
    assert f(-900, 700) == QPoint(-900, 700)
    assert f(9000, 9000) == QPoint(1535 - 84, 816)
    assert left.contains(f(-5000, 500))


def test_unplugged_monitor_brings_her_back(make_app, pump):
    app = make_app()
    app._wanted_home = QPoint(9000, 500)
    app.cat.move_feet(QPoint(9000, 500))
    app._display_changed()
    assert screen_utils.work_areas()[0].contains(app.cat.feet - QPoint(0, 20))


# 4 + 5. animation ----------------------------------------------------------
@pytest.mark.parametrize("state", STATES)
def test_every_frame_exists_and_moves(qapp, state):
    folder = resource_path("assets", "cat", state)
    assert len(list(folder.glob("*.webp"))) == STATES[state]["frames"]
    a = QImage(str(folder / "000.webp"))
    b = QImage(str(folder / f"{STATES[state]['frames'] // 3:03d}.webp"))
    assert not a.isNull() and not b.isNull() and a.hasAlphaChannel()
    assert a.pixelColor(1, 1).alpha() == 0
    assert a != b


def manager(state="idle"):
    now = [0.0]
    m = AnimationManager(AnimationLibrary(), clock=lambda: now[0])

    def run(seconds):
        for _ in range(int(seconds * 50)):
            now[0] += .02
            m.tick()
    m.run = run
    return m


def test_transitions_and_priorities(qapp):
    m, done = manager(), []
    assert m.play("walking", AMBIENT)
    assert m.play("happy", ACTION, lambda: done.append(1))
    assert m.previous[0] == "walking" and m.fade() == 0  # cross-fades out of the old pose
    assert not m.play("grooming", AMBIENT)
    assert m.play("attention", REMINDER)
    assert not m.play("happy", ACTION)
    m.run(5)
    assert m.state == "attention" and m.fade() == 1 and m.previous is None
    m.release("walking")
    assert m.state == "attention"
    m.release("attention")
    assert m.state == "idle" and done == []
    m.play("happy", ACTION, lambda: done.append(1))
    m.run(3)
    assert m.state == "idle" and done == [1]


def test_frame_cache_is_bounded(qapp):
    lib = AnimationLibrary(cache_mb=4)
    for s in ("idle", "walking", "happy"):
        for i in range(24):
            lib.frame(s, i, 240)
    assert lib.bytes <= lib.limit


# interactions ---------------------------------------------------------------
def test_single_click_reacts_then_shows_love(make_app, pump):
    app = make_app()
    QTest.mouseClick(app.cat, Qt.LeftButton, pos=body(app))
    assert app.anim.state == "react"
    assert pump(2, until=lambda: app.anim.state == "love")
    assert app.bubble.isVisible()
    assert pump(3, until=lambda: app.cat.particles.items)


def test_double_click_opens_panel_without_love(make_app, pump):
    app = make_app()
    p = body(app)
    QTest.mouseClick(app.cat, Qt.LeftButton, pos=p)
    QTest.mouseDClick(app.cat, Qt.LeftButton, pos=p)
    assert app.panel.isVisible()
    pump(.8)
    assert app.anim.state != "love" and app.pet.store.get("last_kind") is None
    assert app.panel.values["count"].text() == "0" and "minutes" in app.panel.values["next"].text()


@pytest.mark.parametrize("key,state,kind", [("pet", "petting", "pet"), ("treat", "eating", "treat"), ("play", "playing", "play"),
                                            ("water", "drinking", "water")])
def test_panel_actions(make_app, pump, key, state, kind):
    app = make_app()
    app.panel.open_near(app.cat)
    app.panel.actions[key].click()
    assert app.anim.state == state and app.store.get("last_kind") == kind
    assert app.bubble.isVisible()


def test_sleep_and_wake(make_app, pump):
    app = make_app()
    app.interactions.sleep()
    assert app.pet.asleep and app.settings.get("animations.sleep_mode")
    assert pump(4, until=lambda: app.anim.state == "sleeping")
    app._zzz.timeout.emit()
    assert any(p.kind == "zzz" for p in app.cat.particles.items)
    app.interactions.wake()
    assert not app.pet.asleep and app.anim.state == "yawning"


def test_walk_stays_on_screen_and_near_home(make_app, pump):
    app = make_app()
    start = app.cat.feet.x()
    assert app.brain.walk(start - 40)
    assert app.anim.state == "walking" and app.anim.flipped
    assert pump(4, until=lambda: app.anim.state == "idle")
    assert app.cat.feet.x() == start - 40
    for _ in range(40):
        app.brain.walk()
        if app.brain.walk_target is not None:
            assert abs(app.brain.walk_target - app.home.x()) <= 190 * 1.35
        app.brain.halt()


def test_every_idea_the_brain_has_works(make_app, pump):
    app = make_app()
    for idea in ("look", "groom", "stretch", "yawn", "happy", "walk", "nap"):
        app.wake(silent=True)
        app.anim._to_base()
        assert app.brain.do(idea), idea
        pump(.05)
    assert app.pet.asleep


# 6, 7, 8. the reminder on screen -------------------------------------------
def test_reminder_button_celebrates_and_resets(make_app, pump):
    app = make_app()
    app.reminders._due = app.reminders.mono()
    app.reminders.check()
    app.reminders.check()
    assert app.anim.state == "attention" and not app.bubble.button.isVisible()
    assert pump(2, until=lambda: app.bubble.isVisible())
    assert app.bubble.button.isVisible() and app.bubble.button.text() == "I drank water!"
    QTest.mouseClick(app.bubble.button, Qt.LeftButton)
    QTest.mouseClick(app.bubble.button, Qt.LeftButton)
    assert app.reminders.count_today() == 1
    assert app.anim.state == "happy" and app.cat.particles.items
    assert "Proud of you" in app.bubble.label.text() and not app.bubble.button.isVisible()
    assert app.reminders.seconds_left() > 3590 and not app.reminder_active()


def test_ignored_reminder_leaves_by_itself(make_app, pump, monkeypatch):
    import core.app_controller as ac
    assert 10 <= ac.BUBBLE_SECONDS <= 15
    monkeypatch.setattr(ac, "BUBBLE_SECONDS", .6)
    app = make_app()
    app.reminders._due = app.reminders.mono()
    app.reminders.check()
    assert pump(2, until=lambda: app.bubble.isVisible())
    assert pump(3, until=lambda: not app.bubble.isVisible())
    assert app.anim.state == "idle" and not app.reminders.showing and app.reminders.count_today() == 0
    assert app.reminders.seconds_left() > 3500


def test_end_to_end_with_short_interval(make_app, pump, monkeypatch):
    import core.app_controller as ac
    monkeypatch.setattr(ac, "BUBBLE_SECONDS", .5)
    app = make_app(interval_seconds=2)
    seen = []
    app.reminders.due.connect(seen.append)
    pump(5.2)
    assert len(seen) == 2


def test_hidden_cat_peeks_out_to_remind(make_app, pump):
    app = make_app()
    app.hide_cat()
    assert not app.cat.isVisible() and not app.anim._timer.isActive()
    app.reminders._due = app.reminders.mono()
    app.reminders.check()
    assert app.cat.isVisible()
    pump(1)
    app.bubble.later.click()
    assert pump(3, until=lambda: not app.cat.isVisible())


def test_dragging_during_a_reminder(make_app, pump):
    app = make_app()
    app.preview_reminder()
    pump(1)
    drag(app, pump, -120, -60)
    assert app.anim.state == "attention" and app.bubble.isVisible()


# 10. quiet hours ------------------------------------------------------------
def test_quiet_hours_sleep_and_silence(make_app, pump):
    app = make_app(volume=5)
    assert app.sounds.allowed("mew")
    app.settings.set("quiet_hours.start", "00:00")
    app.settings.set("quiet_hours.end", "23:59")
    app.settings.set("quiet_hours.enabled", True)
    assert app.pet.asleep and not app.sounds.allowed("mew") and not app.sounds.allowed("reminder")
    app.reminders._due = app.reminders.mono()
    app.reminders.check()
    assert not app.reminder_active()
    app.settings.set("quiet_hours.enabled", False)
    assert not app.pet.asleep


def test_sound_switches(make_app):
    app = make_app(volume=5)
    app.settings.set("sound.reminder_sound", False)
    assert app.sounds.allowed("mew") and not app.sounds.allowed("reminder")
    app.settings.set("sound.enabled", False)
    assert not app.sounds.allowed("mew")


def test_every_sound_plays(make_app):
    app = make_app(volume=5)
    for f in resource_path("assets", "sounds").glob("*.wav"):
        assert app.sounds.play(f.stem), f.stem
    app.sounds.stop()


# 12. tray and settings window -----------------------------------------------
def test_tray_menu(make_app, pump):
    app = make_app()
    m = app.tray.menu

    def click(text):
        m.aboutToShow.emit()
        acts = {a.text(): a for a in m.actions()}
        for a in m.actions():
            if a.menu():
                acts.update({x.text(): x for x in a.menu().actions()})
        assert acts[text].isEnabled(), text
        acts[text].trigger()
    assert app.tray.icon.isVisible() and not app.tray.icon.icon().isNull()
    click("Hide Mimi")
    assert not app.cat.isVisible()
    click("Show Mimi")
    assert app.cat.isVisible()
    click("Pet Mimi")
    assert app.anim.state == "petting"
    click("Until I resume")
    assert app.reminders.paused()
    click("Resume reminders")
    assert not app.reminders.paused()
    click("Settings")
    assert app.settings_window.isVisible()


def test_closing_settings_keeps_mimi_alive(make_app, pump):
    app = make_app()
    app.open_settings()
    for i in range(5):
        app.settings_window.go(i)
        pump(.25)
    app.settings_window.close()
    pump(.1)
    assert app.cat.isVisible() and app.reminders._timer.isActive()


def test_all_settings_apply_live(make_app, pump):
    app = make_app()
    app.open_settings()
    s = app.settings
    s.set("general.cat_size", 260)
    assert app.cat.size_px == 260
    s.set("general.opacity", 50)
    assert abs(app.cat.windowOpacity() - .5) < .02
    s.set("system.start_with_windows", True)
    assert app.startup.is_enabled()
    s.set("system.start_with_windows", False)
    assert not app.startup.is_enabled()
    s.set("system.tray_icon", False)
    assert not app.tray.icon.isVisible()
    s.set("general.cat_enabled", False)
    assert not app.cat.isVisible() and app.tray.icon.isVisible()  # always one way back
    s.reset()
    assert app.cat.isVisible() and app.cat.size_px == 190


# welcome --------------------------------------------------------------------
def test_first_run(make_app, pump):
    app = make_app(welcomed=False)
    w = app.welcome
    assert w.isVisible() and not app.cat.isVisible() and not app.startup.is_enabled()
    w.next_button.click()
    w.nick.setText("Princess")
    w.sound.setChecked(False)
    w.done_button.click()
    pump(.2)
    assert app.cat.isVisible() and app.startup.is_enabled() and app.settings.get("general.nickname") == "Princess"
    app.shutdown()
    again = make_app(welcomed=False)
    assert again.welcome is None and again.cat.isVisible()


# 14 + 15. processes ----------------------------------------------------------
def launch(data, *args):
    env = dict(os.environ, MIMI_DATA_DIR=str(data))
    return subprocess.Popen([sys.executable, str(ROOT / "main.py"), *args], env=env, cwd=str(data))


def test_single_instance_and_clean_exit(data):
    (data / "settings.json").write_text(json.dumps({"general": {"welcomed": True}, "sound": {"enabled": False},
                                                    "system": {"start_with_windows": False}}))
    first = launch(data)
    try:
        for _ in range(100):
            if (data / "state.json").exists():
                break
            QTest.qWait(100)
        QTest.qWait(1500)
        assert launch(data, "--startup").wait(15) == 0
        assert first.poll() is None
        assert launch(data, "--quit").wait(15) == 0
        assert first.wait(10) == 0
        log = (data / "mimi.log").read_text(encoding="utf-8")
        assert "Goodbye" in log and "ERROR" not in log and log.count("starting") == 1
    finally:
        if first.poll() is None:
            first.kill()
