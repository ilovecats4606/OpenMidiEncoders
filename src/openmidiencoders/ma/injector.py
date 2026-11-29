"""Injection: keeps the native agent (agent.js, Frida) loaded in the chosen grandMA3 instance.

The agent is the only way into grandMA3 that gives real hardware input. It runs inside app_gma3.exe
(Windows) or app_gma3 (macOS), so OpenMidiEncoders has to run on the grandMA3 computer. On macOS grandMA3 has to
be prepared once before it lets the agent in (macos.py).

Frida delivers its events and the replies to our calls on one thread, so its callback (`_detached`)
only hands things over and never waits: a callback that waits for a lock held by a caller that waits for
a reply would deadlock.
"""
from __future__ import annotations

import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import instances

AGENT = Path(__file__).with_name("agent.js")


@dataclass(frozen=True)
class Status:
    state: str  # off | connecting | connected | starting | unsupported | lost | locked (macOS) | error
    text: str
    pid: int = 0
    version: str = ""
    exec_keys: bool = False  # the agent presses executor buttons through MA's own key step

    @property
    def ready(self) -> bool:
        return self.state == "connected"


class Injector:
    def __init__(self, on_status: Callable[[Status], None] = lambda s: None,
                 frida_module=None, interval: float = 1.0, follow_restarts: bool = True):
        self.on_status = on_status
        self._frida = frida_module
        self.interval = interval
        self.follow_restarts = follow_restarts
        self.target = 0  # pid the user chose
        self.session = None
        self.script = None
        self.status = Status("off", "No grandMA3 selected")
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lost: int = 0  # pid whose session Frida reported detached
        self.redirects_left = 0  # macOS: Frida redirects still in grandMA3 after attaching (should be 0)
        self._thread = threading.Thread(target=self._run, name="injector", daemon=True)
        self._thread.start()

    @property
    def frida(self):
        if self._frida is None:
            import frida  # noqa: PLC0415 - imported when first used
            self._frida = frida
        return self._frida

    # ---- control -------------------------------------------------------------------------------
    def connect(self, pid: int):
        with self._lock:
            if self.target != pid:
                self._detach()
            self.target = pid
        self._set(Status("connecting", f"Connecting to PID {pid}", pid))
        self._wake.set()

    def disconnect(self):
        with self._lock:
            self.target = 0
            self._detach()
        self._set(Status("off", "No grandMA3 selected"))

    def close(self):
        self._stop.set()
        self._wake.set()
        with self._lock:
            self._detach()

    # ---- agent calls -----------------------------------------------------------------------------
    def _rpc(self, name: str, *args):
        sc = self.script
        if sc is None:
            return None
        return getattr(sc.exports_sync, name)(*args)

    def post(self, events: list) -> str:
        """Hardware input: [['k', code, state] | ['t', type, clicks, resolution, pressed, executor, special] |
        ['f', touch bit, on] | ['x', code, state, executor] (executor button)].
        Returns 'ok' or what went wrong."""
        if not events:
            return "ok"
        if not self.status.ready:
            return self.status.text
        try:
            return self._rpc("events", events) or "not connected"
        except Exception as e:  # MA quit in the middle
            return str(e)

    def colors(self, items: list[dict]):
        try:
            return self._rpc("executor_colors", items) if self.status.ready else None
        except Exception:
            return None

    def key_states(self):
        """{'pressed': [VirtualKeyCode, ...], 'active': [function token, ...]} or None."""
        try:
            return self._rpc("key_states") if self.status.ready else None
        except Exception:
            return None

    def encoder_leds(self):
        try:
            return self._rpc("encoder_leds") if self.status.ready else None
        except Exception:
            return None

    # ---- internals -------------------------------------------------------------------------------
    def _set(self, status: Status):
        if status != self.status:
            self.status = status
            self.on_status(status)

    def _attach(self, pid: int):
        session = self.frida.attach(pid)
        session.on("detached", lambda *a: self._detached(pid))
        script = session.create_script(AGENT.read_text(encoding="utf-8"))
        script.load()
        self.session, self.script = session, script
        if sys.platform == "darwin":
            self._remove_redirects(pid)
        self._check()

    def _remove_redirects(self, pid: int):
        """macOS: put back the system code Frida's agent redirects and would leave behind (macos.py)."""
        from . import macos  # noqa: PLC0415

        try:
            items = macos.leftover_redirects(pid)
            if items:
                self._rpc("restore_code", items)
            self.redirects_left = len(macos.leftover_redirects(pid))
        except Exception:
            self.redirects_left = -1  # could not be checked

    def _check(self):
        st = self._rpc("status") or {}
        pid = self.target
        if not st.get("compatible"):
            self._set(Status("unsupported", "This grandMA3 version is not supported "
                             f"(supported: {', '.join(instances.SUPPORTED_VERSIONS)})", pid))
        elif not st.get("ready"):
            self._set(Status("starting", "grandMA3 is starting", pid, st.get("version", "")))
        else:
            self._set(Status("connected", f"Connected to grandMA3 {st.get('version')} (PID {pid})", pid,
                             st.get("version", ""), bool(st.get("execKeys"))))

    def _detached(self, pid: int):  # Frida's thread: hand over only
        self._lost = pid
        self._wake.set()

    def _detach(self):
        sc, se = self.script, self.session
        self.script = self.session = None
        try:
            if sc:
                sc.unload()
            if se:
                se.detach()
        except Exception:
            pass

    def _running(self, pid: int) -> bool:
        """Is `pid` a running grandMA3? (True when that cannot be told.)"""
        try:
            return any(i.pid == pid for i in instances.find(self.frida))
        except Exception:
            return True

    def _follow(self):
        """After grandMA3 quit: attach to the next grandMA3 when exactly one is running."""
        try:
            found = instances.find(self.frida)
        except Exception:
            return
        if len(found) == 1 and found[0].pid != self.target:
            self.target = found[0].pid
            self._set(Status("connecting", f"Connecting to PID {self.target}", self.target))

    def _run(self):
        while not self._stop.is_set():
            with self._lock:
                try:
                    if self._lost:
                        lost, self._lost = self._lost, 0
                        if self.session is not None and self.target == lost:
                            self.session = self.script = None
                            self._set(Status("lost", "grandMA3 has quit", lost))
                    if self.target and self.script is None:
                        if self.status.state == "lost" and self.follow_restarts:
                            self._follow()
                        if self.status.state != "lost":
                            self._attach(self.target)
                    elif self.script is not None:
                        self._check()
                except Exception as e:
                    self._detach()
                    text = str(e).lower()
                    # a crashed grandMA3 can refuse an attach ("access denied") for a moment before it is gone
                    gone = "unable to find process" in text or "not found" in text or not self._running(self.target)
                    if gone:
                        self._set(Status("lost", "grandMA3 is not running", self.target))
                    elif sys.platform == "darwin" and ("unable to access" in text or "permission" in text):
                        # macOS keeps other programs out of a stock grandMA3 (hardened runtime): prepare it once
                        self._set(Status("locked", "macOS does not let OpenMidiEncoders into this grandMA3. Prepare "
                                         "grandMA3 on the grandMA3 page, then start it again.", self.target))
                    else:
                        self._set(Status("error", f"Could not connect: {e}", self.target))
            self._wake.wait(self.interval)
            self._wake.clear()
