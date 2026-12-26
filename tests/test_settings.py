import json
import winreg

import pytest

from core.settings_manager import SettingsManager, StateStore


def test_persist_after_restart(qapp, data):
    s = SettingsManager()
    s.set("general.cat_name", "Luna")
    s.set("general.nickname", "Princess")
    s.set("reminders.interval", 90)
    s.set("reminders.messages", ["Sip! 💧"])
    s.save()
    t = SettingsManager()
    assert (t.get("general.cat_name"), t.get("general.nickname"), t.get("reminders.interval")) == ("Luna", "Princess", 90)
    assert t.get("reminders.messages") == ["Sip! 💧"]
    assert not list(data.glob("*.tmp"))


def test_saves_by_itself(qapp, pump):
    s = SettingsManager()
    s.set("sound.volume", 20)
    assert pump(2, until=s.path.exists)
    assert SettingsManager().get("sound.volume") == 20


@pytest.mark.parametrize("raw", ["", "{oops", "[1,2]", "null", '{"general": 5}'])
def test_broken_file_falls_back_to_defaults(qapp, data, raw):
    (data / "settings.json").write_text(raw)
    s = SettingsManager()
    assert s.get("reminders.interval") == 60 and s.get("general.cat_name") == "Mimi"


def test_bad_values_are_cleaned(qapp, data):
    (data / "settings.json").write_text(json.dumps({
        "general": {"cat_size": 99999, "opacity": "x", "cat_name": "   ", "always_on_top": "yes"},
        "reminders": {"interval": 7, "messages": ["ok", 3, " "]}, "quiet_hours": {"start": "99:99"}, "junk": {"a": 1}}))
    s = SettingsManager()
    assert s.get("general.cat_size") == 320 and s.get("general.opacity") == 100
    assert s.get("general.cat_name") == "Mimi" and s.get("general.always_on_top") is True
    assert s.get("reminders.interval") == 60 and s.get("reminders.messages") == ["ok"]
    assert s.get("quiet_hours.start") == "22:00"


def test_reset(qapp):
    s = SettingsManager()
    s.set("general.welcomed", True)
    s.set("general.cat_size", 300)
    s.set("general.nickname", "Bug")
    s.reset()
    assert s.get("general.cat_size") == 190 and s.get("general.nickname") == ""
    assert SettingsManager().get("general.welcomed") is True


def test_state_store(qapp):
    StateStore().update(home=[5, 6])
    assert StateStore().get("home") == [5, 6]
    assert StateStore().get("home", 0, int) == 0


def test_startup_registration(startup):
    assert not startup.is_enabled()
    assert startup.set_enabled(True) and startup.is_enabled()
    assert "--startup" in startup.command() and startup.command().startswith('"')
    startup.set_enabled(True)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, startup.approved_key) as k:  # switched off in Task Manager
        winreg.SetValueEx(k, "Mimi", 0, winreg.REG_BINARY, b"\x03" + b"\0" * 11)
    assert not startup.is_enabled()
    startup.set_enabled(True)
    assert startup.is_enabled()
    startup.set_enabled(False)
    startup.set_enabled(False)
    assert startup.command() is None


def test_startup_entry_follows_a_moved_exe(startup):
    startup.refresh_path()
    assert startup.command() is None  # never registers by itself
    startup.set_enabled(True)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, startup.run_key) as k:
        winreg.SetValueEx(k, "Mimi", 0, winreg.REG_SZ, r'"C:\old\Mimi.exe" --startup')
    startup.refresh_path()
    assert "old" not in startup.command()
