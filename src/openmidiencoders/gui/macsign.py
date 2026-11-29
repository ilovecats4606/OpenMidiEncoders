"""macOS: preparing grandMA3 for OpenMidiEncoders, restoring MA's original, restarting grandMA3 — the one place
the window does these, used by the grandMA3 page and the Settings page.

Every step that waits (macOS's administrator prompt, grandMA3 quitting and starting) runs on a worker thread, so
the window never freezes; `changed` tells the pages to show the new state, and the questions afterwards (restart now?)
are asked on the GUI thread.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from ..ma import instances, macos
from .widgets import ask, tell

VERSION = "2.5.1.1"


@dataclass(frozen=True)
class SigningState:
    path: str  # grandMA3's program (app_gma3)
    version: str
    installed: bool  # the program exists
    prepared: bool  # signed so OpenMidiEncoders may connect
    original_kept: bool  # MA's original was kept (it can be restored)
    running: instances.Instance | None  # a running grandMA3 from this program
    pending: str  # "prepare" | "restore": grandMA3 runs from before that and has to restart; "" otherwise
    busy: str  # "preparing" | "restoring" | "restarting" | ""


class MacSigning(QObject):
    changed = Signal()
    _done = Signal(str, str, object)  # job, error, parent widget (worker -> GUI thread)

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.busy = ""
        self.restarting_pid = 0
        self.restored: set[int] = set()  # grandMA3s still running from before the original came back
        self._done.connect(self._finished)

    # ---- what there is ----------------------------------------------------------------------------
    def state(self) -> SigningState:
        running = next((i for i in self.app.instances if i.path), None)
        self.restored &= {i.pid for i in self.app.instances}
        path = running.path if running else str(macos.default_app(VERSION))
        version = (running.version if running else "") or VERSION
        installed = Path(path).is_file()
        prepared = installed and macos.attachable(path)
        pending = ""
        if running and running.restart_needed:
            pending = "prepare"
        elif running and not prepared and running.pid in self.restored:
            pending = "restore"
        return SigningState(path, version, installed, prepared, macos.backup_of(path, version).is_file(), running,
                            pending, self.busy)

    # ---- actions ----------------------------------------------------------------------------------
    def prepare(self, parent):
        st = self.state()
        if self.busy or not st.installed:
            return
        if not ask(parent, "Prepare grandMA3",
                   "macOS keeps other programs out of grandMA3, so OpenMidiEncoders cannot give it hardware input yet.",
                   "Prepare…", "Not now",
                   "Preparing signs grandMA3's program again on this Mac with one more permission: that tools such as "
                   "OpenMidiEncoders may work inside it (com.apple.security.get-task-allow). grandMA3 itself is not "
                   "changed, and the original is kept so "
                   "it can be restored. macOS asks for an administrator password, and grandMA3 has to restart once "
                   "afterwards."):
            return
        self._run("preparing", parent, lambda: macos.prepare(st.path, st.version))

    def restore(self, parent):
        st = self.state()
        if self.busy or not st.original_kept:
            return
        if not ask(parent, "Restore grandMA3's original",
                   "grandMA3 gets MA Lighting's own signature back. OpenMidiEncoders can then no longer connect to it.",
                   "Restore original…", "Cancel",
                   "OpenMidiEncoders lets go of grandMA3 first. macOS asks for an administrator password, and grandMA3 "
                   "has to restart once afterwards. You can prepare it again at any time."):
            return
        # let go now: after the restart this grandMA3 keeps OpenMidiEncoders out, and nothing should try to reconnect
        if st.running and self.app.service.injector.target == st.running.pid:
            self.app.disconnect_ma()
        else:
            self.app.user_disconnected = True
        pid = st.running.pid if st.running else 0

        def restore():
            error = macos.restore(st.path, st.version)
            if not error and pid:
                self.restored.add(pid)
            return error
        self._run("restoring", parent, restore)

    def restart(self, parent, inst: instances.Instance | None = None):
        inst = inst or self.state().running
        if self.busy or inst is None:
            return
        self.restarting_pid = inst.pid
        self.restored.discard(inst.pid)
        prepared = macos.attachable(inst.path)
        if prepared:
            self.app.user_disconnected = False  # connect to the restarted grandMA3 by itself
        self._run("restarting", parent, lambda: macos.restart(inst.path, inst.pid))

    # ---- internals --------------------------------------------------------------------------------
    def _run(self, job: str, parent, fn):
        self.busy = job
        self.changed.emit()

        def work():
            try:
                error = fn()
            except Exception as e:  # never leave the window busy
                error = str(e) or "failed"
            self._done.emit(job, error, parent)
        threading.Thread(target=work, name=f"grandma3-{job}", daemon=True).start()

    def _finished(self, job: str, error: str, parent):
        self.busy = ""
        self.restarting_pid = 0
        self._refresh()
        self.changed.emit()
        if error == "Cancelled":
            return
        titles = {"preparing": "Prepare grandMA3", "restoring": "Restore grandMA3's original",
                  "restarting": "Restart grandMA3"}
        if error:
            what = {"preparing": "prepared", "restoring": "restored", "restarting": "restarted"}[job]
            tell(parent, titles[job], f"grandMA3 could not be {what}.", error)
            return
        st = self.state()
        if job == "preparing":
            self.restored.clear()
        if job in ("preparing", "restoring") and st.running is not None:
            text = ("grandMA3 has to restart once before OpenMidiEncoders can connect." if job == "preparing" else
                    "grandMA3 runs with MA Lighting's signature again after one restart.")
            if ask(parent, "Restart grandMA3", text, "Restart grandMA3", "Later",
                   "OpenMidiEncoders quits grandMA3 (will show the timeout popup) and starts it again"
                   "again" + (", then connects to it." if job == "preparing" else ".")):
                self.restart(parent, st.running)
        elif job == "preparing":
            tell(parent, "grandMA3 is prepared", "Start grandMA3; OpenMidiEncoders then connects to it.")
        elif job == "restoring":
            tell(parent, "grandMA3's original is back", "grandMA3 runs with MA Lighting's own signature again.")

    def _refresh(self):
        try:
            self.app.instances = instances.find()
        except Exception:
            pass
