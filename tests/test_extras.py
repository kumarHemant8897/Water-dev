"""Version 1.1: logic with fake clocks, then the real windows."""
import datetime as dt
import json
import wave
import zipfile

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from core import companionship as co
from core.keepsakes import GiftError, Keepsakes
from core.reminder_manager import ReminderManager, pick_message, fill
from core.settings_manager import SettingsManager, StateStore
from utils.system_utils import resource_path

NOTE = {"from_name": "Sam", "notes": ["I miss you", "  ", "Call me!"], "envelopes": [{"title": "you're sad", "text": "Hug!"}, {"title": "empty", "text": ""}],
        "days": [{"name": "Birthday", "date": "2000-03-05", "message": "Happy birthday!"}, {"name": "bad", "date": "tomorrow"}],
        "countdown": {"title": "Until we meet", "date": "2027-01-10"}}


# -- keepsakes and gift files -------------------------------------------------
@pytest.fixture
def pic(tmp_path):
    f = tmp_path / "big photo.png"
    img = QImage(2400, 1200, QImage.Format_RGB32)
    img.fill(QColor("orange"))
    img.setText("Secret", "location")
    img.save(str(f))
    return f


@pytest.fixture
def wav(tmp_path):
    f = tmp_path / "hello.wav"
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050)
        w.writeframes(b"\0\0" * 2205)
    return f


def test_gift_round_trip(qapp, tmp_path, pic, wav):
    a = Keepsakes(tmp_path / "his")
    a.update(**NOTE)
    assert a.add_photo(pic) and a.set_voice(wav)
    a.update(photos=[{**a.mine["photos"][0], "caption": "Us"}])
    a.export_gift(tmp_path / "x.mimigift")
    b = Keepsakes(tmp_path / "hers")
    b.update(notes=["my own"])
    assert b.unpack_new([tmp_path]) and not b.unpack_new([tmp_path])  # opened once only
    b = Keepsakes(tmp_path / "hers")
    assert b.all("notes") == ["I miss you", "Call me!", "my own"] and b.from_name == "Sam"
    assert [e["title"] for e in b.all("envelopes")] == ["you're sad"]
    (path, caption), = b.photos()
    img = QImage(str(path))
    assert caption == "Us" and max(img.width(), img.height()) == 1000 and b"location" not in path.read_bytes()
    assert b.voice().read_bytes() == wav.read_bytes()
    assert b.countdown(dt.date(2027, 1, 1)) == ("we meet", 9) and b.countdown(dt.date(2027, 1, 11)) is None
    assert b.days_on(dt.date(2027, 3, 5))[0]["name"] == "Birthday" and not b.days_on(dt.date(2027, 3, 6))


def test_new_gift_replaces_the_old_one_but_not_my_notes(qapp, tmp_path, pic):
    a, b = Keepsakes(tmp_path / "a"), Keepsakes(tmp_path / "b")
    b.update(notes=["mine"])
    a.update(notes=["one"])
    a.add_photo(pic)
    a.export_gift(tmp_path / "1.mimigift")
    b.import_gift(tmp_path / "1.mimigift")
    a.remove_photo(a.mine["photos"][0]["file"])
    a.update(notes=["two"])
    a.export_gift(tmp_path / "2.mimigift")
    b.import_gift(tmp_path / "2.mimigift")
    assert b.all("notes") == ["two", "mine"] and not b.photos()
    assert [f.name for f in (tmp_path / "b" / "keepsakes" / "gift").iterdir()] == ["notes.json"]


@pytest.mark.parametrize("names", [["../../evil.jpg"], ["C:\\evil.wav"], ["run.exe"], ["a/b.jpg"]])
def test_hostile_gift_cannot_write_elsewhere(qapp, tmp_path, names):
    g = tmp_path / "g.mimigift"
    with zipfile.ZipFile(g, "w") as z:
        z.writestr("notes.json", json.dumps({"photos": [{"file": n} for n in names], "voice": names[0], "notes": ["hi"]}))
        for n in names:
            z.writestr(n, b"x")
    k = Keepsakes(tmp_path / "k")
    k.import_gift(g)
    assert k.all("notes") == ["hi"] and not k.photos() and k.voice() is None
    assert not [f for f in tmp_path.rglob("*") if f.name in ("evil.jpg", "evil.wav", "run.exe", "b.jpg")]


@pytest.mark.parametrize("raw", [b"", b"not a zip", None])
def test_broken_gift_is_refused(qapp, tmp_path, raw):
    g = tmp_path / "g.mimigift"
    if raw is None:
        with zipfile.ZipFile(g, "w") as z:
            z.writestr("notes.json", "{nope")
    else:
        g.write_bytes(raw)
    k = Keepsakes(tmp_path / "k")
    with pytest.raises(GiftError):
        k.import_gift(g)
    assert not k.unpack_new([tmp_path]) and not k.has_gift()


def test_photo_and_voice_reject_other_files(qapp, tmp_path):
    bad = tmp_path / "x.jpg"
    bad.write_text("no")
    k = Keepsakes(tmp_path / "k")
    assert not k.add_photo(bad) and not k.set_voice(bad)


# -- friendship, helpers, focus, calendar ---------------------------------------
def test_friendship_levels_and_cooldown(qapp, clock):
    f = co.Friendship(StateStore(), clock.wall)
    ups = []
    f.level_up.connect(ups.append)
    for _ in range(20):
        f.add("drank")
    assert f.points == 3 and f.level == 1  # once per ten minutes
    for _ in range(4):
        clock.advance(601)
        f.add("drank")
    assert f.points == 15 and f.level == 2 and ups == [2]
    assert f.unlocked("scarf") and not f.unlocked("crown") and "scarf" in f.news(2)
    f.store.update(friendship=9999)
    assert f.level == len(co.LEVELS) and f.progress() == 1.0


@pytest.fixture
def helpers(qapp, clock):
    clock.w = dt.datetime(2027, 1, 5, 12, 0).timestamp()
    h = co.HelperReminders(StateStore(), clock.mono, clock.wall)
    h.fired = []
    h.due.connect(lambda i, t: h.fired.append(t))
    return h


def test_helper_every_and_at(helpers, clock):
    assert not any(h["on"] for h in helpers.items)  # nothing nags unless switched on
    helpers.set_items([{"text": "Eyes", "kind": "every", "minutes": 30, "on": True}, {"text": "Lunch", "kind": "at", "time": "13:00", "on": True}])
    for _ in range(130):
        clock.advance(30)
        helpers.check()
    assert sorted(helpers.fired) == ["Eyes", "Eyes", "Lunch"]
    clock.advance(86400)
    helpers.check()
    helpers.check()
    assert helpers.fired.count("Lunch") == 2
    assert co.HelperReminders(StateStore(), clock.mono, clock.wall).items[0]["text"] == "Eyes"


def test_helper_rules(helpers, clock):
    helpers.set_items([{"text": "Early", "kind": "at", "time": "09:00", "on": True}, {"text": "Eyes", "kind": "every", "minutes": 5, "on": True}])
    helpers.check()
    assert helpers.fired == []  # already past when it was added
    helpers.blocked = lambda: True
    clock.advance(3600)
    helpers.check()
    assert helpers.fired == []
    helpers.blocked = lambda: False
    helpers.busy = lambda: True
    helpers.check()
    assert helpers.fired == []
    helpers.busy = lambda: False
    helpers.check()
    helpers.check()
    assert helpers.fired == ["Eyes"]
    helpers.set_items([{"text": "Late", "kind": "at", "time": "14:00", "on": True}])
    clock.w = dt.datetime(2027, 1, 5, 19, 0).timestamp()
    helpers.check()
    assert "Late" not in helpers.fired  # five hours late is no longer helpful


@pytest.mark.parametrize("junk", [None, "x", [1, {}], [{"text": 5}], [{"text": "a", "minutes": True, "time": "77:00", "id": 4}]])
def test_helper_junk(junk):
    for h in co.clean_helpers(junk):
        assert h["minutes"] == 60 and h["time"] == "13:00" and isinstance(h["id"], str)


def test_focus_timer(qapp, clock):
    f, done = co.FocusTimer(clock.mono), []
    f.finished.connect(done.append)
    f.start(25)
    clock.advance(24 * 60)
    f.check()
    assert done == [] and f.left() == pytest.approx(60)
    clock.advance(61)
    f.check()
    f.check()
    assert done == ["focus"] and f.phase is None


def test_calendar():
    d = dt.date
    assert co.season(d(2026, 12, 26)) == "snow" and co.season(d(2027, 3, 1)) == "petals" and co.season(d(2027, 6, 1)) is None
    assert co.season(d(2027, 6, 1), "leaves") == "leaves" and co.season(d(2026, 12, 26), "off") is None
    assert co.festive_outfit(d(2026, 12, 25)) == "santa_hat" and co.festive_outfit(d(2027, 1, 1)) == "party_hat"
    assert co.is_diwali(d(2027, 10, 29)) and not co.is_diwali(d(2027, 11, 5))
    assert co.fortune(d(2027, 1, 1)) == co.fortune(d(2027, 1, 1))
    assert len({co.fortune(d(2027, 1, 1) + dt.timedelta(i)) for i in range(30)}) > 15
    at = lambda h, m=0: co.part_of_day(dt.datetime(2027, 1, 1, h, m))
    assert (at(8), at(14), at(20), at(23, 30), at(1), at(4)) == ("morning", "afternoon", "evening", "night", "night", None)


def test_snooze_week_and_hinglish(qapp, clock):
    s = SettingsManager()
    r = ReminderManager(s, StateStore(), clock.mono, clock.wall)
    r.start()
    n = []
    r.due.connect(n.append)

    def run(seconds):  # in small steps: one big jump would look like the laptop slept
        for _ in range(seconds // 30):
            clock.advance(30)
            r.check()
    run(3600)
    assert len(n) == 1
    r.snooze(10)
    assert r.seconds_left() == pytest.approx(600)
    run(570)
    assert len(n) == 1
    run(30)
    assert len(n) == 2
    r.acknowledge()
    r.acknowledge()
    assert r.seconds_left() == pytest.approx(3600) and [c for _, c in r.week()] == [0] * 6 + [2]
    clock.advance(86400)
    assert [c for _, c in r.week()] == [0] * 5 + [2, 0]
    s.set("reminders.language", "hinglish")
    s.set("general.nickname", "Jaan")
    seen = {fill(pick_message(s), s) for _ in range(300)}
    assert "Paani pi lo, Jaan! 💧" in seen and "Ek ghanta ho gaya! Chalo, paani break! 💧" in seen and not any("{" in x for x in seen)
    r.stop()


# -- on the real desktop ------------------------------------------------------
def fill_gift(app):
    app.extras.keepsakes.update(**{**NOTE, "days": [], "countdown": {}})


def test_menu_gains_gifts_only_when_there_are_some(make_app):
    from ui.tray_manager import fill_menu
    app = make_app()
    names = lambda: (fill_menu(app.menu, app, False), [a.text() for a in app.menu.actions()])[1]
    assert "Open when..." not in names() and "Little things" in names()
    fill_gift(app)
    assert "Open when..." in names() and "Read me a love note" in names()


def test_love_notes_do_not_repeat(make_app):
    app = make_app()
    fill_gift(app)
    said = []
    for _ in range(2):
        assert app.extras.love_note()
        said.append(app.bubble.label.text())
    assert len(set(said)) == 2 and all(t.endswith("~ Sam") for t in said) and app.anim.state == "love"


def test_letter(make_app, pump):
    app = make_app()
    fill_gift(app)
    app.extras.open_letters()
    w = app.extras.letters
    assert w.isVisible() and len(w.buttons) == 1
    w.buttons[0].click()
    assert w.text.text() == "Hug!" and app.store.get("letters_read") == ["you're sad"]


def test_photo_card(make_app, pic, pump):
    app = make_app()
    assert not app.extras.show_photo()
    app.extras.keepsakes.add_photo(pic)
    assert app.extras.show_photo() and app.extras.photo.isVisible()
    QTest.mouseClick(app.extras.photo, Qt.LeftButton)
    assert not app.extras.photo.isVisible()


def test_special_day_and_countdown(make_app, monkeypatch):
    app = make_app()
    x = app.extras
    x.keepsakes.update(**NOTE)
    monkeypatch.setattr(x, "today", lambda: dt.date(2027, 3, 5))
    x._spoke = -1e9
    x.house()
    assert app.cat.outfit == "party_hat" and app.bubble.label.text() == "Happy birthday!"
    assert any(p.kind == "confetti" for p in app.cat.particles.items)
    app.bubble.hide()
    assert not x._special()  # once a day
    monkeypatch.setattr(x, "today", lambda: dt.date(2027, 1, 3))
    app.panel.refresh()
    assert app.panel.count.text() == "7 days until we meet 💞"


def test_greets_once_and_not_too_often(make_app, monkeypatch):
    app = make_app()
    x = app.extras
    monkeypatch.setattr(co, "part_of_day", lambda t: "morning")
    x.house()
    assert not app.bubble.isVisible()  # not the second she appears
    x._spoke = -1e9
    x.house()
    assert app.bubble.isVisible()
    app.bubble.hide()
    app.anim._to_base()
    x._spoke = -1e9
    x.house()
    assert not app.bubble.isVisible()


@pytest.mark.parametrize("name", [k for k, *_ in co.OUTFITS if k != "none"])
def test_outfits_draw_on_every_state(make_app, name):
    app = make_app()
    for state in app.anim.lib.states:
        bare = app.anim.lib.frame(state, 3, 200)
        app.cat.set_outfit(name)
        out = app.cat._dressed(bare, state, 3, 200)
        assert out.height() == 260
    app.anim._enter("idle", 0, None, 0, False)
    app.anim.previous = None
    dressed = app.cat.grab().toImage()
    app.cat.set_outfit("none")
    assert dressed != app.cat.grab().toImage()


def test_locked_outfit_is_not_worn(make_app, monkeypatch):
    app = make_app()
    monkeypatch.setattr(app.extras, "today", lambda: dt.date(2027, 6, 1))
    app.settings.set("companions.outfit", "crown")
    assert app.cat.outfit == "none"
    app.store.update(friendship=500)
    app.extras.dress()
    assert app.cat.outfit == "crown"


def test_corner_and_friend(make_app, pump):
    app = make_app()
    s = app.settings
    home = app.extras.home
    assert home.isVisible() and home.windowFlags() & Qt.WindowTransparentForInput
    s.set("companions.friend", True)
    f = app.extras.friend
    assert f.cat.isVisible() and abs(f.cat.feet.x() - app.home.x()) >= 150
    f.pet()
    assert f.anim.state == "petting"
    app.hide_cat()
    assert not f.cat.isVisible() and not home.isVisible()
    app.show_cat()
    assert f.cat.isVisible() and home.isVisible()
    s.set("companions.friend", False)
    s.set("companions.cushion", False)
    assert app.extras.friend is None and not home.isVisible()


def test_friend_follows_when_mimi_moves_house(make_app, pump):
    app = make_app()
    app.settings.set("companions.friend", True)
    f = app.extras.friend
    app.home = app._wanted_home = app.home - QPoint(120, 0)
    f.think()
    assert f.anim.state == "walking"
    assert pump(8, until=lambda: abs(f.cat.feet.x() - f.spot().x()) < 3)


def test_yarn_game(make_app, pump, monkeypatch):
    app = make_app()
    x = app.extras
    x.throw_yarn()
    x._throws = 1
    assert x.yarn.isVisible() and app.busy()
    start = app.cat.feet.x()
    x.yarn.throw(-500, -200)
    assert pump(12, until=lambda: app.anim.state == "playing")
    assert app.cat.feet.x() < start and not x.yarn.isVisible()
    assert pump(6, until=lambda: x.game is None)


def test_reminder_ends_a_game(make_app):
    app = make_app()
    app.extras.play_laser()
    assert app.extras.laser.isVisible() and app.extras.laser.windowFlags() & Qt.WindowTransparentForInput
    app.preview_reminder()
    assert app.extras.game is None and not app.extras.laser.isVisible() and app.anim.state == "attention"


def test_breathing(make_app, monkeypatch):
    app = make_app()
    app.extras.breathe()
    assert app.anim.state == "meditating" and app.extras.breath.isVisible()
    app.extras.breath._end(True)
    assert app.anim.state == "idle" and "lovely" in app.bubble.label.text()


def test_focus_holds_reminders_then_celebrates(make_app, pump):
    app = make_app()
    app.extras.start_focus(25)
    assert app.pet.asleep and app.reminders.blocked()
    app.reminders._due = app.reminders.mono()
    app.reminders.check()
    assert not app.reminder_active()
    app.extras.focus._end = 0
    app.extras.focus.check()
    assert not app.pet.asleep and app.extras.focus.phase == "break" and not app.reminders.blocked()
    assert "You did it" in app.bubble.label.text()


def test_waits_while_away_or_full_screen(make_app, monkeypatch):
    import core.app_controller as ac
    app = make_app()
    monkeypatch.setattr(ac, "idle_seconds", lambda: 999)
    assert app.reminders.blocked()
    monkeypatch.setattr(ac, "idle_seconds", lambda: 3)
    monkeypatch.setattr(ac, "fullscreen_app_running", lambda: True)
    assert app.reminders.blocked()
    app.settings.set("reminders.smart", False)
    assert not app.reminders.blocked()


def test_helper_reminder_on_screen(make_app, pump):
    app = make_app()
    app.helper_due("a", "Stretch!")
    assert pump(2, until=lambda: app.bubble.isVisible())
    assert app.bubble.button.text() == "Done!" and not app.pet.thirsty
    app.reminders._due = app.reminders.mono()
    app.reminders.check()  # water comes due at the same moment: no second bubble, asks again soon
    assert app.bubble.label.text() == "Stretch!" and app.reminders.seconds_left() < 61
    app.bubble.button.click()
    assert app.reminders.count_today() == 0 and app.anim.state == "happy" and not app.reminder_active()
    app.helper_due("b", "Lunch!")
    pump(1)
    app.bubble.later.click()
    assert 590 < app._snoozed["b"][0] - app.reminders.mono() <= 600


def test_snooze_button_on_water(make_app, pump):
    app = make_app()
    app.preview_reminder()
    pump(1)
    app.bubble.later.click()
    assert 590 < app.reminders.seconds_left() <= 600 and not app.reminder_active()


def test_todo_and_mood(make_app, pump):
    app = make_app()
    x = app.extras
    x.todo.open_by(app.cat)
    x.todo.entry.setText("  buy   milk ")
    QTest.keyClick(x.todo.entry, Qt.Key_Return)
    pump(.1)
    x.todo.rows.itemAt(0).widget().click()
    assert app.store.get("todos") == [{"text": "buy milk", "done": True}]
    x.todo._clear()
    assert app.store.get("todos") == []
    x._mood_picked("tired")
    assert app.store.get("moods")[-1][1] == "tired" and app.bubble.isVisible()


def test_settings_pages_edit_notes_and_helpers(make_app, pump):
    app = make_app()
    app.open_settings()
    w = app.settings_window
    w.notes.setPlainText("Hello you\n\nBye")
    w.envelopes.rows[0][0].findChildren(type(w.notes))[0].setPlainText("Dear...")
    w.helper_rows.values()
    w.helper_rows.rows[0][0].findChildren(type(w.nav[0]).__mro__[1])[0]
    w.close()
    k = app.extras.keepsakes.mine
    assert k["notes"] == ["Hello you", "Bye"] and k["envelopes"] == [{"title": "you miss me", "text": "Dear..."}] and k["days"] == []
    assert not w.outfit_buttons["crown"].isEnabled() and w.outfit_buttons["ribbon"].isEnabled()


def test_gift_next_to_the_program_is_announced(make_app, data):
    k = Keepsakes(data / "other")
    k.update(**NOTE)
    k.export_gift(data / "For you.mimigift")
    app = make_app()
    assert app.extras._new_gift and app.extras.keepsakes.from_name == "Sam"
    app.extras.announce_gift()
    assert "Sam" in app.bubble.label.text()
    app.open_settings()
    page = app.settings_window
    assert not page.gift_card.isHidden() and "I miss you" not in page.notes.toPlainText()  # surprises stay surprises


def test_voice_playback_and_recorder_commands(qapp, tmp_path, wav):
    from utils import sound_utils as su
    assert su.play_file(wav)
    su.stop_file()
    assert not su.play_file(tmp_path / "missing.wav")
    su._mci("open new type waveaudio alias mimitest")  # same format setup as a recording, without using the microphone
    su._mci("set mimitest time format ms bitspersample 16 channels 1 samplespersec 22050 bytespersec 44100 alignment 2")
    su._mci("close mimitest")


def test_new_assets_exist():
    for k, *_ in co.OUTFITS[1:]:
        assert resource_path("assets", "outfits", f"{k}.webp").exists()
    m = json.loads(resource_path("assets", "friend", "manifest.json").read_text())
    for s, v in m.items():
        assert len(list(resource_path("assets", "friend", s).glob("*.webp"))) == v["frames"]
