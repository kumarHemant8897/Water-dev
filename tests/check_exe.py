"""Black-box check of the packaged Mimi.exe (not collected by pytest).
Usage: python tests/check_exe.py            Takes about 75 s: a relaunch waits 60 s before an overdue reminder.
"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import winreg
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
u, k = ctypes.windll.user32, ctypes.windll.kernel32
k.OpenProcess.restype = wintypes.HANDLE
u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
u.GetAncestor.restype = wintypes.HWND
u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
u.GetForegroundWindow.restype = wintypes.HWND
u.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
failed = []


def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name, extra, flush=True)
    if not ok:
        failed.append(name)


def windows(pid):
    out = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(h), ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(wintypes.HWND(h)):
            t = ctypes.create_unicode_buffer(100)
            u.GetWindowTextW(wintypes.HWND(h), t, 100)
            out[t.value] = h
        return True
    u.EnumWindows(cb, 0)
    return out


def wait(fn, s=15):
    end = time.time() + s
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(.1)
    return None


class PMC(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("pf", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in "abcdefg"] + [("private", ctypes.c_size_t)]


def usage(pid):
    h = k.OpenProcess(0x1000 | 0x10, False, pid)
    t = [ctypes.c_ulonglong() for _ in range(4)]
    k.GetProcessTimes(wintypes.HANDLE(h), *map(ctypes.byref, t))
    m = PMC(cb=ctypes.sizeof(PMC))
    k.K32GetProcessMemoryInfo(wintypes.HANDLE(h), ctypes.byref(m), m.cb)
    k.CloseHandle(wintypes.HANDLE(h))
    return (t[2].value + t[3].value) / 1e7, m.private / 1e6


RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
tmp = Path(tempfile.mkdtemp(prefix="mimi exe "))
app = tmp / "Moved Here" / "Mimi"
shutil.copytree(ROOT / "dist" / "Mimi", app)
exe, data = app / "Mimi.exe", tmp / "data"
data.mkdir()
env = {n: os.environ[n] for n in ("SystemRoot", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "USERPROFILE") if n in os.environ}
env.update(PATH=r"C:\Windows\System32", MIMI_DATA_DIR=str(data))
run = lambda *a: subprocess.Popen([str(exe), *a], env=env, cwd=str(tmp))
had_entry = False
p = None
try:
    # first run -> welcome
    t0 = time.time()
    p = run()
    check("first run shows the welcome window", wait(lambda: "Hello from Mimi" in windows(p.pid)), f"({time.time() - t0:.1f} s to appear)")
    run("--quit").wait(15)
    check("quits cleanly from the welcome screen", wait(lambda: p.poll() is not None) and p.returncode == 0)

    # logon start: overdue reminder, stale startup entry left by a moved exe
    (data / "settings.json").write_text(json.dumps({"general": {"welcomed": True, "nickname": "Princess"}, "reminders": {"smart": False}, "talk": {"greetings": False}, "sound": {"volume": 5}}))
    (data / "state.json").write_text(json.dumps({"next_due": time.time() - 5000, "home": [700, 500], "feet": [700, 500]}))
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN) as key:
        try:
            had_entry = winreg.QueryValueEx(key, "Mimi")[0]
        except OSError:
            winreg.SetValueEx(key, "Mimi", 0, winreg.REG_SZ, r'"C:\gone\Mimi.exe" --startup')
    before = u.GetForegroundWindow()
    started = time.time()
    p = run("--startup")
    cat = wait(lambda: windows(p.pid).get("Mimi"))
    check("starts in the background with only the cat and her cushion visible", cat and set(windows(p.pid)) <= {"Mimi", "Mimi's corner"})
    time.sleep(1)
    check("does not take focus", u.GetForegroundWindow() != cat, "(unchanged)" if u.GetForegroundWindow() == before else "")
    if not had_entry:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as key:
            cmd = winreg.QueryValueEx(key, "Mimi")[0]
        check("startup entry follows the moved exe", cmd == f'"{exe}" --startup')
        check("the registered command line runs", subprocess.Popen(cmd, env=env).wait(15) == 0, "(a second copy steps aside)")
    ex = u.GetWindowLongW(cat, -20) & 0xFFFFFFFF
    check("layered, topmost, no-activate tool window", all(ex & b for b in (0x80000, 0x8, 0x08000000, 0x80)))
    r = wintypes.RECT()
    u.GetWindowRect(wintypes.HWND(cat), ctypes.byref(r))
    w, h = r.right - r.left, r.bottom - r.top
    hit = lambda fx, fy: u.GetAncestor(wintypes.HWND(u.WindowFromPoint(wintypes.POINT(int(r.left + w * fx), int(r.top + h * fy)))), 2)
    check("restores its saved position", abs((r.left + r.right) / 2 - 700 * u.GetDpiForWindow(wintypes.HWND(cat)) / 96) < 3, f"({w}x{h} px)")
    check("clicks on the cat reach the cat", hit(.5, .70) == cat)
    check("clicks on transparent areas pass through", all(hit(*q) != cat for q in ((.02, .02), (.98, .3), (.03, .5), (.5, .05))))

    c0, _ = usage(p.pid)
    t0 = time.time()
    time.sleep(20)
    c1, mem = usage(p.pid)
    cpu = (c1 - c0) / (time.time() - t0) * 100
    check("light on resources", cpu / os.cpu_count() < 1 and mem < 200, f"(CPU {cpu:.1f}% of one core = {cpu / os.cpu_count():.2f}% total, {mem:.0f} MB private)")

    run().wait(15)
    st = wait(lambda: windows(p.pid).get("Mimi settings"))
    check("launching again opens settings in the same copy", st)
    u.PostMessageW(wintypes.HWND(st), 0x10, 0, 0)
    check("closing settings keeps Mimi running", wait(lambda: "Mimi settings" not in windows(p.pid)) and p.poll() is None)

    for _ in range(3):  # resume broadcasts, as Windows sends them
        u.PostMessageW(wintypes.HWND(cat), 0x218, 0x12, 0)
    shown = wait(lambda: "Mimi says" in windows(p.pid), 80)
    check("overdue reminder appears once she has settled in", shown and time.time() - started > 55, f"(after {time.time() - started:.0f} s)")
    due = json.loads((data / "state.json").read_text())["next_due"]
    check("next reminder is one hour later", abs(due - time.time() - 3600) < 5)
    run("--quit").wait(15)
    check("exits cleanly", wait(lambda: p.poll() is not None) and p.returncode == 0)
    log = (data / "mimi.log").read_text(encoding="utf-8")
    check("no errors in the log", "ERROR" not in log and "WARNING" not in log)
finally:
    if p and p.poll() is None:
        p.kill()
    if not had_entry:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "Mimi")
        except OSError:
            pass
    time.sleep(1)
    shutil.rmtree(tmp, ignore_errors=True)
print("ALL PASSED" if not failed else f"FAILED: {failed}")
sys.exit(bool(failed))
