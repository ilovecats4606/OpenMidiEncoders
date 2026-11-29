"""macOS: letting OpenMidiEncoders into grandMA3.

grandMA3 onPC for macOS is signed with the hardened runtime, so macOS refuses every other program access to
its memory (task_for_pid), also one of the same user, unless the program is the system's debugger or the
target allows debugging. The agent (Frida) needs that access, so a stock grandMA3 cannot be connected to.

"Preparing" grandMA3 re-signs its app_gma3 (the program inside "grandMA3 onPC <version>.app") ad hoc, with
MA's own entitlements plus `com.apple.security.get-task-allow` ("may be debugged"). Nothing else changes: same
code, same hardened runtime, same entitlements otherwise. It needs an administrator's password once (the app is
in /Applications), and grandMA3 has to be started again afterwards. Before the first change the original
app_gma3 (with MA's signature) is copied to ~/Library/Application Support/OpenMidiEncoders/originals/<version>/,
and "Restore" puts it back. Installing or updating grandMA3 also brings back MA's original.

Everything here runs MA's tools (codesign, PlistBuddy) and is only used on macOS.
"""
from __future__ import annotations

import os
import plistlib
import shlex
import subprocess
from pathlib import Path

GET_TASK_ALLOW = "com.apple.security.get-task-allow"
_cache: dict[tuple[str, float], bool] = {}


def support_dir() -> Path:
    return Path.home() / "Library" / "Application Support" / "OpenMidiEncoders"


def entitlements(executable: str) -> dict:
    """The entitlements an executable is signed with ({} when unsigned or unreadable)."""
    try:
        out = subprocess.run(["/usr/bin/codesign", "-d", "--entitlements", "-", "--xml", executable],
                             capture_output=True, timeout=10).stdout
        start = out.find(b"<?xml")
        return plistlib.loads(out[start:]) if start >= 0 else {}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def attachable(executable: str) -> bool:
    """May OpenMidiEncoders attach to this grandMA3? (It allows debugging.) Cached until the file changes."""
    try:
        key = (executable, os.stat(executable).st_mtime)
    except OSError:
        return False
    if key not in _cache:
        _cache[key] = bool(entitlements(executable).get(GET_TASK_ALLOW))
    return _cache[key]


def backup_of(executable: str, version: str) -> Path:
    return support_dir() / "originals" / (version or "unknown") / Path(executable).name


def prepare_script(executable: str, version: str) -> str:
    """Shell commands (run as administrator) that keep the original and re-sign app_gma3 with get-task-allow."""
    exe, backup = shlex.quote(executable), shlex.quote(str(backup_of(executable, version)))
    ent = "/tmp/openmidiencoders-entitlements.plist"
    return " && ".join([
        f"mkdir -p {shlex.quote(str(backup_of(executable, version).parent))}",
        f"(test -f {backup} || cp -p {exe} {backup})",
        f"/usr/bin/codesign -d --entitlements :- {exe} > {ent} 2>/dev/null",
        f"(/usr/libexec/PlistBuddy -c 'Add :{GET_TASK_ALLOW} bool true' {ent} 2>/dev/null || "
        f"/usr/libexec/PlistBuddy -c 'Set :{GET_TASK_ALLOW} true' {ent})",
        f"/usr/bin/codesign -f -s - --options runtime --entitlements {ent} {exe}",
        f"rm -f {ent}",
    ])


def restore_script(executable: str, version: str) -> str:
    return f"cp -p {shlex.quote(str(backup_of(executable, version)))} {shlex.quote(executable)}"


def run_as_admin(script: str) -> str:
    """Runs shell commands with administrator rights; macOS asks for the password. Returns '' or the error."""
    apple = f"do shell script {_applescript_string(script)} with administrator privileges"
    try:
        r = subprocess.run(["/usr/bin/osascript", "-e", apple], capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError) as e:
        return str(e)
    if r.returncode:
        err = (r.stderr or "").strip()
        return "Cancelled" if "-128" in err else (err or f"failed ({r.returncode})")
    _cache.clear()
    return ""


def _applescript_string(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def prepare(executable: str, version: str) -> str:
    # created as this user first, so only originals/ belongs to the administrator (settings stay writable)
    support_dir().mkdir(parents=True, exist_ok=True)
    return run_as_admin(prepare_script(executable, version))


def restore(executable: str, version: str) -> str:
    if not backup_of(executable, version).is_file():
        return "The original grandMA3 program was not kept (reinstall grandMA3 to get it back)"
    return run_as_admin(restore_script(executable, version))


# ---- Frida's leftover redirects -------------------------------------------------------------------------
# Frida's agent on macOS (its "unwind sitter") redirects a function in libunwind and one in libdyld into its own
# code and leaves the redirects in place when it is unloaded, pointing at freed memory: grandMA3's next C++
# exception would then crash it. The system libraries sit in the shared cache at the same address in every process,
# so OpenMidiEncoders compares them in grandMA3 with its own (clean) copy and has the agent put the original bytes
# back (agent.js restoreCode). Checked: one clean session, and a controller killed with -9, both left them.
SITTER_IMAGES = ("/usr/lib/system/libunwind.dylib", "/usr/lib/system/libdyld.dylib")


def is_redirect(code: bytes) -> bool:
    """Frida's two arm64 redirect forms at the start of `code`: `ldr x16|x17, #lit ; br x16|x17` or
    `adrp x16|x17, page ; br x16|x17`."""
    if len(code) < 8:
        return False
    first, second = int.from_bytes(code[:4], "little"), int.from_bytes(code[4:8], "little")
    reg = first & 0x1F
    if reg not in (16, 17) or second != (0xD61F0000 | (reg << 5)):
        return False
    return (first & 0xFF000000) == 0x58000000 or (first & 0x9F000000) == 0x90000000


def _text_range(image: str) -> tuple[int, int] | None:
    """(address, size) of a loaded system image's __TEXT in this process."""
    import ctypes  # noqa: PLC0415
    import struct  # noqa: PLC0415

    ctypes.CDLL(image)
    dyld = ctypes.CDLL(None)
    dyld._dyld_image_count.restype = ctypes.c_uint32
    dyld._dyld_get_image_header.restype = ctypes.c_void_p
    dyld._dyld_get_image_name.restype = ctypes.c_char_p
    dyld._dyld_get_image_vmaddr_slide.restype = ctypes.c_long
    for i in range(dyld._dyld_image_count()):
        if dyld._dyld_get_image_name(i).decode(errors="replace") != image:
            continue
        h, slide = dyld._dyld_get_image_header(i), dyld._dyld_get_image_vmaddr_slide(i)
        ncmds = struct.unpack("<I", ctypes.string_at(h + 16, 4))[0]
        off = h + 32
        for _ in range(ncmds):
            cmd, size = struct.unpack("<II", ctypes.string_at(off, 8))
            if cmd == 0x19 and ctypes.string_at(off + 8, 16).split(b"\0")[0] == b"__TEXT":  # LC_SEGMENT_64
                vmaddr, vmsize = struct.unpack("<QQ", ctypes.string_at(off + 24, 16))
                return vmaddr + slide, vmsize
            off += size
    return None


def leftover_redirects(pid: int) -> list[dict]:
    """[{address, original}] of every Frida redirect in libunwind / libdyld of process `pid`, with the bytes this
    process has there. Empty when nothing is redirected or the process cannot be read."""
    import ctypes  # noqa: PLC0415

    libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
    libc.mach_task_self.restype = ctypes.c_uint32
    libc.mach_vm_read_overwrite.argtypes = [ctypes.c_uint32, ctypes.c_uint64, ctypes.c_uint64, ctypes.c_void_p,
                                            ctypes.POINTER(ctypes.c_uint64)]
    task = ctypes.c_uint32()
    if libc.task_for_pid(libc.mach_task_self(), pid, ctypes.byref(task)) != 0:
        return []
    out = []
    try:
        for image in SITTER_IMAGES:
            r = _text_range(image)
            if r is None:
                continue
            start, size = r
            for page in range(0, size, 0x4000):
                n = min(0x4000, size - page)
                buf, got = ctypes.create_string_buffer(n), ctypes.c_uint64()
                if libc.mach_vm_read_overwrite(task.value, start + page, n, buf, ctypes.byref(got)) != 0:
                    continue
                theirs, mine = buf.raw, ctypes.string_at(start + page, n)
                if theirs == mine:
                    continue
                for i in range(0, n - 8, 4):
                    if theirs[i:i + 8] != mine[i:i + 8] and is_redirect(theirs[i:i + 8]):
                        original = mine[i:i + 16]
                        if len(original) == 16 and not is_redirect(original):  # our own copy must be clean
                            out.append({"address": hex(start + page + i), "original": original.hex()})
    finally:
        libc.mach_port_deallocate(libc.mach_task_self(), task)
    return out


RESTORE_JS = """
function isRedirect(at) {
  const first = at.readU32(), second = at.add(4).readU32(), reg = first & 0x1f;
  if ((reg !== 16 && reg !== 17) || second !== ((0xd61f0000 | (reg << 5)) >>> 0)) return false;
  return ((first & 0xff000000) >>> 0) === 0x58000000 || ((first & 0x9f000000) >>> 0) === 0x90000000;
}
rpc.exports = { restore(items) {
  const done = [];
  for (const it of items) {
    const at = ptr(it.address);
    if (!isRedirect(at)) continue;
    const bytes = it.original.match(/../g).map(b => parseInt(b, 16));
    Memory.patchCode(at, bytes.length, (w) => { w.writeByteArray(bytes); });
    done.push(it.address);
  }
  return done;
} };
"""


def remove_redirects(session, pid: int) -> list[str]:
    """For dev tools that load their own Frida scripts: the same clean-up as the agent's restoreCode, from a small
    helper script in `session` (the helper is unloaded again; the redirects stay removed). Call it right after
    attaching. Returns the addresses restored."""
    items = leftover_redirects(pid)
    if not items:
        return []
    script = session.create_script(RESTORE_JS)
    script.load()
    try:
        return script.exports_sync.restore(items)
    finally:
        script.unload()


def restart(executable: str, pid: int, timeout: float = 90.0) -> str:
    """Quits grandMA3 the normal way (it may ask about saving the show) and starts it again. Returns '' or why not.
    Blocks until it was started again (run it off the GUI thread)."""
    import time  # noqa: PLC0415

    from .instances import bundle_of  # noqa: PLC0415

    app = bundle_of(executable)
    if app is None:
        return "grandMA3's app was not found"
    # grandMA3onPC is the app macOS knows; quitting it ends app_gma3 too
    subprocess.run(["/usr/bin/osascript", "-e", f'tell application "{app}" to quit'], capture_output=True, timeout=30)
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            os.kill(pid, 0)
        except OSError:
            break
        time.sleep(0.5)
    else:
        return "grandMA3 did not quit (is a dialog open in it?)"
    time.sleep(2)  # app_system winds down
    r = subprocess.run(["/usr/bin/open", str(app)], capture_output=True, text=True, timeout=30)
    return "" if r.returncode == 0 else (r.stderr.strip() or "grandMA3 could not be started")


def default_app(version: str = "2.5.1.1") -> Path:
    return Path("/Applications") / f"grandMA3 onPC {version}.app" / "Contents" / "MacOS" / "app_gma3"
