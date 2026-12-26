import time
import uuid

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication


class Clock:
    """Independent monotonic and wall clocks that tests can move by hand."""

    def __init__(self, wall=1_800_000_000.0):
        self.m, self.w = 5000.0, wall

    def mono(self):
        return self.m

    def wall(self):
        return self.w

    def advance(self, s):
        self.m += s
        self.w += s


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    return app


@pytest.fixture(autouse=True)
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("MIMI_DATA_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def pump(qapp):
    def run(seconds=.05, until=None):
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            qapp.processEvents()
            if until and until():
                return True
            time.sleep(.004)
        for _ in range(5):  # a busy machine may have spent the whole budget in one batch
            qapp.processEvents()
            time.sleep(.01)
        return bool(until and until())
    return run


@pytest.fixture
def startup():
    import winreg
    from core.startup_manager import StartupManager
    root = rf"Software\MimiTests-{uuid.uuid4().hex[:8]}"
    yield StartupManager("Mimi", root + r"\Run", root + r"\Approved")
    for sub in (r"\Run", r"\Approved", ""):
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, root + sub)
        except OSError:
            pass


@pytest.fixture
def make_app(qapp, startup, monkeypatch):
    import core.app_controller as ac
    monkeypatch.setattr(ac, "fullscreen_app_running", lambda: False)
    monkeypatch.setattr(ac, "idle_seconds", lambda: 0)
    from utils import system_utils
    monkeypatch.setattr(system_utils, "idle_seconds", lambda: 0)
    made = []

    def make(welcomed=True, volume=0, **kw):
        from core.settings_manager import SettingsManager
        if welcomed:
            s = SettingsManager()
            s.set("general.welcomed", True)
            s.set("sound.volume", volume)
            s.save()
        app = ac.MimiApp(qapp, startup=startup, **kw)
        app.start()
        app.brain._tick.stop()  # deterministic: no spontaneous behaviour
        made.append(app)
        return app
    yield make
    for a in made:
        a.shutdown()
        for w in (a.cat, a.bubble, a.panel, a.settings_window, a.welcome):
            if w is not None:
                w.deleteLater()
        qapp.aboutToQuit.disconnect(a.shutdown)
        a.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
