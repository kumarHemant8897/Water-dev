# PyInstaller spec.  Run from the project root:  pyinstaller build/mimi.spec --noconfirm
import os
import re
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo,
                                                 VarStruct, VSVersionInfo)
ROOT = os.path.dirname(SPECPATH)
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=(1, 0, 0, 0), prodvers=(1, 0, 0, 0)),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("FileDescription", "Mimi - Your Little Desktop Companion"), StringStruct("ProductName", "Mimi"),
        StringStruct("FileVersion", "1.0.0"), StringStruct("ProductVersion", "1.0.0"), StringStruct("OriginalFilename", "Mimi.exe")])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])
a = Analysis([os.path.join(ROOT, "main.py")], pathex=[ROOT],
             datas=[(os.path.join(ROOT, "assets"), "assets"), (os.path.join(ROOT, "config"), "config")],
             excludes=["tkinter", "PIL", "unittest", "pytest", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick",
                       "PySide6.QtSvg", "ssl", "_ssl", "sqlite3", "lzma", "_lzma", "bz2", "_bz2"])
drop = re.compile(r"opengl32sw|Qt6(Quick|Qml|Pdf|Network|Svg|OpenGL|VirtualKeyboard)|translations|plugins[\\/](tls|networkinformation|"
                  r"platforminputcontexts|generic|iconengines)|q(minimal|offscreen|direct2d)\.dll|q(gif|icns|jpeg|pdf|svg|tga|tiff|wbmp)\.dll|libcrypto|libssl", re.I)
a.binaries = [b for b in a.binaries if not drop.search(b[0])]
a.datas = [d for d in a.datas if not drop.search(d[0])]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Mimi", console=False, upx=False,
          icon=os.path.join(ROOT, "assets", "icons", "mimi.ico"), version=version)
coll = COLLECT(exe, a.binaries, a.datas, name="Mimi", upx=False)
