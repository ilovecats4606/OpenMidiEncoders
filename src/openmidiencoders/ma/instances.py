"""Running grandMA3 onPC instances: pid, version and show.

Windows: app_gma3.exe, found with Frida; version and show from the window title ("Display 1 onPC 2.5.1.1 [MyShow]").
macOS: app_gma3 inside "grandMA3 onPC <version>.app", found with libproc; the version from the app bundle, the show
from the window title when macOS shares window titles with OpenMidiEncoders (Screen Recording permission), and
whether OpenMidiEncoders may attach to it (see macos.py).
"""
from __future__ import annotations

import ctypes
import re
import sys
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

PROCESS = "app_gma3.exe" if sys.platform == "win32" else "app_gma3"
SUPPORTED_VERSIONS = ("2.5.1.1",)


@dataclass(frozen=True)
class Instance:
    pid: int
    title: str = ""  # "Display 1 onPC 2.5.1.1 [MyShow]"
    path: str = ""  # the executable (macOS)
    bundle_version: str = ""  # from the app bundle's Info.plist (macOS)
    attachable: bool = True  # macOS: grandMA3 lets OpenMidiEncoders in (prepared, see macos.py)
    restart_needed: bool = False  # macOS: prepared, but this process started before that (restart it)

    @property
    def version(self) -> str:
        m = re.search(r"onPC (\d+(?:\.\d+){1,3})", self.title)
        return m.group(1) if m else self.bundle_version

    @property
    def show(self) -> str:
        m = re.search(r"\[(.*)\]\s*$", self.title)
        return m.group(1) if m else ""

    @property
    def supported(self) -> bool:
        return self.version in SUPPORTED_VERSIONS

    def describe(self) -> str:
        parts = [f"grandMA3 onPC {self.version}" if self.version else "grandMA3"]
        if self.show:
            parts.append(f"show {self.show}")
        parts.append(f"PID {self.pid}")
        return " · ".join(parts)


def window_titles() -> dict[int, str]:
    """pid -> title of its first visible top-level window that has one."""
    if sys.platform == "darwin":
        return _window_titles_darwin()
    if sys.platform != "win32":
        return {}
    user32 = ctypes.windll.user32
    titles: dict[int, str] = {}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                titles.setdefault(pid.value, buf.value)
        return True

    user32.EnumWindows(each, 0)
    return titles


def find(frida_module=None) -> list[Instance]:
    """Every running grandMA3 onPC, newest window title first."""
    if sys.platform == "darwin" and (frida_module is None or getattr(frida_module, "__name__", "") == "frida"):
        return _find_darwin()  # (a test double passed as frida_module lists its own processes)
    if frida_module is None:
        import frida as frida_module  # noqa: PLC0415 - optional at import time (tests)
    titles = window_titles()
    found = [Instance(p.pid, titles.get(p.pid, "")) for p in frida_module.get_local_device().enumerate_processes()
             if p.name.lower() in ("app_gma3.exe", "app_gma3")]
    return sorted(found, key=lambda i: (not i.title, i.pid))


# ---- macOS ------------------------------------------------------------------------------------------------
def bundle_of(executable: str) -> Path | None:
    """…/grandMA3 onPC 2.5.1.1.app/Contents/MacOS/app_gma3 -> …/grandMA3 onPC 2.5.1.1.app"""
    p = Path(executable)
    for parent in p.parents:
        if parent.suffix == ".app" and (parent / "Contents" / "Info.plist").is_file():
            return parent
    return None


def bundle_version(executable: str) -> str:
    app = bundle_of(executable)
    if app is None:
        return ""
    try:
        import plistlib  # noqa: PLC0415
        with open(app / "Contents" / "Info.plist", "rb") as f:
            return str(plistlib.load(f).get("CFBundleVersion", ""))
    except (OSError, ValueError):
        return ""


def _processes_darwin() -> list[tuple[int, str]]:
    """(pid, executable path) of this user's processes that are visible to it."""
    lib = ctypes.CDLL("/usr/lib/libproc.dylib")
    n = lib.proc_listallpids(None, 0)
    if n <= 0:
        return []
    pids = (ctypes.c_int * (n + 64))()
    n = lib.proc_listallpids(pids, ctypes.sizeof(pids))
    out = []
    buf = ctypes.create_string_buffer(4096)
    for pid in pids[:max(0, n)]:
        if pid > 0 and lib.proc_pidpath(pid, buf, ctypes.sizeof(buf)) > 0:
            out.append((pid, buf.value.decode(errors="replace")))
    return out


def _window_titles_darwin() -> dict[int, str]:
    """pid -> window title, through CoreGraphics. Without the Screen Recording permission macOS leaves the
    titles of other apps' windows out: then this is empty and only the version (from the bundle) is known."""
    try:
        cf = ctypes.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cg = ctypes.CDLL("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
    except OSError:
        return {}
    vp = ctypes.c_void_p
    cg.CGWindowListCopyWindowInfo.restype = vp
    cg.CGWindowListCopyWindowInfo.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
    cf.CFArrayGetCount.restype = ctypes.c_long
    cf.CFArrayGetCount.argtypes = [vp]
    cf.CFArrayGetValueAtIndex.restype = vp
    cf.CFArrayGetValueAtIndex.argtypes = [vp, ctypes.c_long]
    cf.CFDictionaryGetValue.restype = vp
    cf.CFDictionaryGetValue.argtypes = [vp, vp]
    cf.CFStringCreateWithCString.restype = vp
    cf.CFStringCreateWithCString.argtypes = [vp, ctypes.c_char_p, ctypes.c_uint32]
    cf.CFStringGetCString.restype = ctypes.c_bool
    cf.CFStringGetCString.argtypes = [vp, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
    cf.CFNumberGetValue.restype = ctypes.c_bool
    cf.CFNumberGetValue.argtypes = [vp, ctypes.c_int, vp]
    cf.CFRelease.argtypes = [vp]
    utf8 = 0x08000100
    key_pid = cf.CFStringCreateWithCString(None, b"kCGWindowOwnerPID", utf8)
    key_name = cf.CFStringCreateWithCString(None, b"kCGWindowName", utf8)
    titles: dict[int, str] = {}
    info = cg.CGWindowListCopyWindowInfo(1 | 16, 0)  # on screen only, no desktop elements
    if not info:
        return titles
    try:
        buf = ctypes.create_string_buffer(1024)
        for i in range(cf.CFArrayGetCount(info)):
            d = cf.CFArrayGetValueAtIndex(info, i)
            num, name = cf.CFDictionaryGetValue(d, key_pid), cf.CFDictionaryGetValue(d, key_name)
            pid = ctypes.c_int(0)
            if not num or not name or not cf.CFNumberGetValue(num, 3, ctypes.byref(pid)):  # kCFNumberSInt32Type
                continue
            if cf.CFStringGetCString(name, buf, len(buf), utf8) and buf.value:
                titles.setdefault(pid.value, buf.value.decode(errors="replace"))
    finally:
        cf.CFRelease(info)
        cf.CFRelease(key_pid)
        cf.CFRelease(key_name)
    return titles


def process_start(pid: int) -> float:
    """When process `pid` started (seconds since the epoch; 0 when unknown), from libproc's BSD info."""
    try:
        lib = ctypes.CDLL("/usr/lib/libproc.dylib")
        buf = ctypes.create_string_buffer(136)  # struct proc_bsdinfo
        if lib.proc_pidinfo(pid, 3, ctypes.c_uint64(0), buf, 136) != 136:  # PROC_PIDTBSDINFO
            return 0.0
        import struct  # noqa: PLC0415
        sec, usec = struct.unpack_from("<QQ", buf.raw, 120)  # pbi_start_tvsec, pbi_start_tvusec
        return sec + usec / 1e6
    except (OSError, AttributeError):
        return 0.0


def _started_before(pid: int, executable: str) -> bool:
    try:
        changed = Path(executable).stat().st_mtime
    except OSError:
        return False
    started = process_start(pid)
    return bool(started) and started < changed


def _find_darwin() -> list[Instance]:
    from . import macos  # noqa: PLC0415

    procs = [(pid, path) for pid, path in _processes_darwin() if Path(path).name == PROCESS]
    if not procs:
        return []
    try:
        titles = _window_titles_darwin()
    except (OSError, AttributeError, ValueError):
        titles = {}
    found = []
    for pid, path in procs:
        prepared = macos.attachable(path)
        # the signature counts from the next start: a grandMA3 started before it was prepared still keeps us out
        stale = prepared and _started_before(pid, path)
        found.append(Instance(pid, titles.get(pid, ""), path, bundle_version(path), prepared and not stale, stale))
    return sorted(found, key=lambda i: (not i.title, i.pid))
