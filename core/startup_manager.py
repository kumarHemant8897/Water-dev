"""Start with Windows, through the per-user Run key (no administrator rights needed)."""
from __future__ import annotations

import sys
import winreg
from pathlib import Path

from utils.system_utils import is_frozen, log

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
APPROVED = r"Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run"


def launch_command() -> str:
    if is_frozen():
        return f'"{sys.executable}" --startup'
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    main = Path(__file__).resolve().parent.parent / "main.py"
    return f'"{pyw if pyw.exists() else exe}" "{main}" --startup'


class StartupManager:
    def __init__(self, name="Mimi", run_key=RUN, approved_key=APPROVED):
        self.name, self.run_key, self.approved_key = name, run_key, approved_key

    def _read(self, key):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                return winreg.QueryValueEx(k, self.name)[0]
        except OSError:
            return None

    def _delete(self, key):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, self.name)
        except FileNotFoundError:
            pass

    def command(self):
        return self._read(self.run_key)

    def is_enabled(self) -> bool:
        """False too when the user switched Mimi off in Task Manager > Startup apps."""
        flag = self._read(self.approved_key)
        return self.command() is not None and not (flag and flag[0] & 1)

    def set_enabled(self, on: bool) -> bool:
        try:
            if on:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.run_key) as k:
                    winreg.SetValueEx(k, self.name, 0, winreg.REG_SZ, launch_command())
            else:
                self._delete(self.run_key)
            self._delete(self.approved_key)
            return True
        except OSError:
            log.exception("Could not change the startup entry")
            return False

    def refresh_path(self):
        """If Mimi.exe was moved, point the existing entry at its new home."""
        cur = self.command()
        if cur is not None and cur != launch_command():
            try:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.run_key) as k:
                    winreg.SetValueEx(k, self.name, 0, winreg.REG_SZ, launch_command())
            except OSError:
                log.exception("Could not refresh the startup entry")
