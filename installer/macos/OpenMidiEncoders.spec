# PyInstaller spec for OpenMidiEncoders on macOS (run by build.sh): OpenMidiEncoders.app
import re
from pathlib import Path

ROOT = Path(SPECPATH).parents[1]
PKG = ROOT / "src" / "openmidiencoders"
VERSION = re.search(r'__version__ = "([^"]+)"', (PKG / "__init__.py").read_text(encoding="utf-8")).group(1)

a = Analysis(
    [str(ROOT / "installer" / "launch.py")],
    pathex=[str(ROOT / "src")],
    datas=[
        (str(PKG / "ma" / "agent.js"), "openmidiencoders/ma"),
        (str(PKG / "ma" / "plugin"), "openmidiencoders/ma/plugin"),
        (str(PKG / "gui" / "check.svg"), "openmidiencoders/gui"),
    ],
    hiddenimports=["mido.backends.rtmidi", "rtmidi"],  # mido loads its backend by name
    excludes=["tkinter", "unittest", "pytest", "numpy", "PIL", "pygame", "pydantic", "pydantic_core", "IPython",
              "matplotlib", "mido.backends.pygame", "mido.backends.portmidi", "mido.backends.amidi"],
)
# Qt parts a widgets app does not need
UNUSED_QT = ("QtQml", "QtQuick", "QtVirtualKeyboard", "QtPdf", "QtWebEngine", "Qt3D", "QtMultimedia",
             "PySide6/translations", "platforminputcontexts")
a.binaries = [b for b in a.binaries if not any(u in b[0] for u in UNUSED_QT)]
a.datas = [d for d in a.datas if not any(u in d[0] for u in UNUSED_QT)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="OpenMidiEncoders", console=False, upx=False,
          argv_emulation=False, target_arch=None, codesign_identity=None)
coll = COLLECT(exe, a.binaries, a.datas, name="OpenMidiEncoders", upx=False)
app = BUNDLE(
    coll,
    name="OpenMidiEncoders.app",
    icon=str(ROOT / "build" / "OpenMidiEncoders.icns"),
    bundle_identifier="org.openmidiencoders.OpenMidiEncoders",
    version=VERSION,
    info_plist={
        "CFBundleName": "OpenMidiEncoders",
        "CFBundleDisplayName": "OpenMidiEncoders",
        "CFBundleShortVersionString": VERSION,
        "CFBundleVersion": VERSION,
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "NSLocalNetworkUsageDescription": "Apps such as commandPad on other computers can connect to "
                                          "OpenMidiEncoders when you allow it on the Apps page.",
    },
)
