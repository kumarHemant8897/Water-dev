"""Mimi - Your Little Desktop Companion."""
from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from utils.system_utils import APP_NAME, VERSION, SingleInstance, log, setup_logging


def main() -> int:
    instance = SingleInstance()
    if "--quit" in sys.argv:  # used by the uninstaller
        instance.send_quit()
        return 0
    if not instance.acquire():
        if "--startup" not in sys.argv:
            instance.send_show()
        return 0
    setup_logging()
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setStyle("Fusion")
    app.setQuitOnLastWindowClosed(False)
    from core.app_controller import MimiApp
    log.info("Mimi %s starting", VERSION)
    mimi = MimiApp(app, instance)
    mimi.start()
    code = app.exec()
    instance.release()
    return code


if __name__ == "__main__":
    sys.exit(main())
