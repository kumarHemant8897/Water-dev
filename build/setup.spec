# One-file installer around the already built dist/Mimi folder.
import os
ROOT = os.path.dirname(SPECPATH)
a = Analysis([os.path.join(ROOT, "tools", "installer.py")], datas=[(os.path.join(ROOT, "build", "work", "app.zip"), ".")],
             excludes=["tkinter", "PIL", "PySide6", "ssl", "_ssl", "sqlite3", "unittest"])
exe = EXE(PYZ(a.pure), a.scripts, a.binaries, a.datas, name="MimiSetup", console=False, upx=False,
          icon=os.path.join(ROOT, "assets", "icons", "mimi.ico"))
