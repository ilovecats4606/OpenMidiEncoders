# PyInstaller spec for OpenMidiEncoders (run by build.ps1). The version comes from the package.
import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

ROOT = Path(SPECPATH).parent
PKG = ROOT / "src" / "openmidiencoders"
VERSION = re.search(r'__version__ = "([^"]+)"', (PKG / "__init__.py").read_text(encoding="utf-8")).group(1)
NUMBERS = tuple(int(x) for x in VERSION.split(".")) + (0,)

version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS),
    kids=[StringFileInfo([StringTable("040904B0", [
        StringStruct("ProductName", "OpenMidiEncoders"),
        StringStruct("FileDescription", "OpenMidiEncoders"),
        StringStruct("ProductVersion", VERSION),
        StringStruct("FileVersion", VERSION),
        StringStruct("OriginalFilename", "OpenMidiEncoders.exe"),
    ])]), VarFileInfo([VarStruct("Translation", [1033, 1200])])],
)

a = Analysis(
    [str(ROOT / "installer" / "launch.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(PKG / "ma" / "agent.js"), "openmidiencoders/ma"),
        (str(PKG / "ma" / "plugin"), "openmidiencoders/ma/plugin"),
        (str(PKG / "gui" / "check.svg"), "openmidiencoders/gui"),
    ],
    hiddenimports=["mido.backends.rtmidi", "rtmidi"],  # mido loads its backend by name
    # what other installed packages would drag in, but OpenMidiEncoders does not use
    excludes=["tkinter", "unittest", "pytest", "numpy", "PIL", "pygame", "pydantic", "pydantic_core", "win32com",
              "pythoncom", "pywintypes", "win32api", "pythonwin", "IPython", "matplotlib",
              "mido.backends.pygame", "mido.backends.portmidi", "mido.backends.amidi"],
)
# Qt parts a widgets app does not need (QML/Quick come in with the virtual keyboard input plugin)
UNUSED_QT = ("Qt6Qml", "Qt6Quick", "Qt6VirtualKeyboard", "Qt6Pdf", "opengl32sw", "qpdf", "platforminputcontexts",
             "PySide6/translations")
a.binaries = [b for b in a.binaries if not any(u in b[0].replace("\\", "/") for u in UNUSED_QT)]
a.datas = [d for d in a.datas if not any(u in d[0].replace("\\", "/") for u in UNUSED_QT)]
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="OpenMidiEncoders",
    icon=str(ROOT / "installer" / "OpenMidiEncoders.ico"),
    version=version_info,
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="OpenMidiEncoders", upx=False)
