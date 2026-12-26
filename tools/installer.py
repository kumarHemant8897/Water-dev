"""MimiSetup.exe: a tiny per-user installer / uninstaller (standard library only, no administrator rights).

--silent       no questions, do not start Mimi afterwards
--uninstall    remove Mimi (settings are kept unless the user says otherwise)
MIMI_SETUP_SANDBOX=<folder>  redirects every file and registry name; used to test the real executable safely.
"""
import ctypes
import os
import shutil
import subprocess
import sys
import time
import winreg
import zipfile
from pathlib import Path

VERSION = "1.1.0"
TITLE = "Mimi"
SILENT = "--silent" in sys.argv
BOX = os.environ.get("MIMI_SETUP_SANDBOX")
NAME = "MimiSetupTest" if BOX else "Mimi"
LOCAL = Path(BOX or os.environ["LOCALAPPDATA"])
TARGET = LOCAL / "Programs" / "Mimi"
UNINSTALL = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{NAME}"
RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
NO_WINDOW = 0x08000000


def ask(text, flags):
    return ctypes.windll.user32.MessageBoxW(None, text, TITLE, flags | 0x40000)


def clean_env():
    """Children must not inherit this one-file bundle's private temp folder."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("_MEI", "_PYI"))}


def folders():
    if BOX:
        return Path(BOX) / "StartMenu", Path(BOX) / "Desktop"
    out = []
    for csidl in (2, 16):  # Programs, Desktop (follows OneDrive redirection)
        buf = ctypes.create_unicode_buffer(260)
        ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buf)
        out.append(Path(buf.value))
    return out


def shortcut(folder):
    folder.mkdir(parents=True, exist_ok=True)
    env = dict(clean_env(), LNK=str(folder / "Mimi.lnk"), EXE=str(TARGET / "Mimi.exe"), DIR=str(TARGET))
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:LNK);$s.TargetPath=$env:EXE;"
                    "$s.WorkingDirectory=$env:DIR;$s.Description='Your little desktop companion';$s.Save()"],
                   env=env, creationflags=NO_WINDOW, check=False)


def stop_running():
    exe = TARGET / "Mimi.exe"
    if not exe.exists():
        return
    subprocess.run([str(exe), "--quit"], env=clean_env(), check=False)
    for _ in range(50):  # wait until Windows lets go of the file
        try:
            with open(exe, "ab"):
                return
        except OSError:
            time.sleep(.2)
    raise RuntimeError("Mimi is still running. Please exit her from the tray icon and try again.")


def install():
    if not SILENT and ask("Hello! May I move in? 🐱\n\nMimi will be installed just for you, no administrator needed.", 0x41) != 1:
        return
    stop_running()
    shutil.rmtree(TARGET / "_internal", ignore_errors=True)
    TARGET.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(Path(sys._MEIPASS) / "app.zip") as z:
        z.extractall(TARGET)
    for gift in Path(sys.executable).parent.glob("*.mimigift"):  # surprises that came along with the installer
        shutil.copy2(gift, TARGET / gift.name)
    shutil.copy2(sys.executable, TARGET / "Uninstall Mimi.exe")
    for f in folders():
        shortcut(f)
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as k:
        for n, v in {"DisplayName": "Mimi - Your Little Desktop Companion", "DisplayVersion": VERSION, "Publisher": "Made with love",
                     "DisplayIcon": str(TARGET / "Mimi.exe"), "InstallLocation": str(TARGET),
                     "UninstallString": f'"{TARGET / "Uninstall Mimi.exe"}" --uninstall'}.items():
            winreg.SetValueEx(k, n, 0, winreg.REG_SZ, v)
        for n in ("NoModify", "NoRepair"):
            winreg.SetValueEx(k, n, 0, winreg.REG_DWORD, 1)
    if not SILENT:
        subprocess.Popen([str(TARGET / "Mimi.exe")], cwd=str(TARGET), env=clean_env())


def uninstall():
    if not SILENT and ask("Remove Mimi from this computer? 🥺", 0x34) != 6:
        return
    stop_running()
    for f in folders():
        (f / "Mimi.lnk").unlink(missing_ok=True)
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL)
    except OSError:
        pass
    if not BOX:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, "Mimi")
        except OSError:
            pass
        data = Path(os.environ["APPDATA"]) / "Mimi"
        if not SILENT and data.exists() and ask("Also forget her settings, names and messages?", 0x124) == 6:
            shutil.rmtree(data, ignore_errors=True)
    shutil.rmtree(TARGET / "_internal", ignore_errors=True)
    (TARGET / "Mimi.exe").unlink(missing_ok=True)
    for gift in TARGET.glob("*.mimigift"):
        gift.unlink()
    # This program cannot delete itself while running, so a hidden helper finishes a moment later.
    subprocess.Popen('cmd /c ping -n 4 127.0.0.1 >nul & del /q "Uninstall Mimi.exe" & cd .. & rmdir Mimi', cwd=str(TARGET),
                     env=clean_env(), creationflags=NO_WINDOW)


if __name__ == "__main__":
    try:
        uninstall() if "--uninstall" in sys.argv else install()
    except Exception as e:
        if SILENT:
            raise
        ask(f"Something went wrong:\n{e}", 0x10)
        sys.exit(1)
