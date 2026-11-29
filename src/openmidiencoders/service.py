"""Wires OpenMidiEncoders together: injection, plugin faders, engine, MIDI and the API.
Used by the GUI and by the headless mode."""
from __future__ import annotations

import threading
import time

from .api.server import ApiServer
from .config import Settings
from .engine import Engine
from .ma.injector import Injector, Status
from .ma.plugin import FaderWriter, ReportReader
from .midi.mapping import Router
from .midi.ports import Inputs
from .network import Access

TICK = 0.05  # s between reads of grandMA3's key state (backlights)
COLOR_EVERY = 3  # ticks between LED colour reads
MIDI_SCAN_INTERVAL = 2.0  # s between checks for unplugged / re-plugged MIDI ports


class Service:
    def __init__(self, settings: Settings, frida_module=None, faders: FaderWriter | None = None,
                 reports: ReportReader | None = None):
        self.settings = settings
        self.faders = faders or FaderWriter()
        self.injector = Injector(on_status=self._ma_status, frida_module=frida_module,
                                 follow_restarts=settings.follow_restarts)
        self.engine = Engine(self.injector, self.faders)
        self.reports = reports or ReportReader(self._plugin_line)
        self.router = Router(self.engine, settings.bindings)
        self.midi = Inputs(on_message=self.router.handle, on_closed=lambda port: self.engine.release_source("midi"))
        self.on_clients = lambda clients: None  # GUI hook: the connected apps [{"name", "address"}]
        self.api = self._make_api()
        self._stop = threading.Event()
        self._plugin_was = False
        self._ticker = threading.Thread(target=self._tick, name="ticker", daemon=True)

    def start(self):
        self.reports.start()
        self.api.start()
        self.midi.set_ports(self.settings.midi_inputs)
        self._ticker.start()

    def stop(self):
        self._stop.set()
        self.midi.close()
        self.api.stop()
        self.injector.close()
        self.reports.close()
        self.faders.close()

    # grandMA3 selection
    def connect(self, pid: int):
        self.injector.connect(pid)

    def disconnect(self):
        self.injector.disconnect()

    def set_follow_restarts(self, on: bool):
        self.settings.follow_restarts = self.injector.follow_restarts = on

    # MIDI
    def set_midi_inputs(self, names: list[str]):
        self.settings.midi_inputs = list(names)
        self.midi.set_ports(names)

    # API
    def restart_api(self, port: int, access: Access) -> str:
        """Listen on a new port / networks. Returns '' or the error."""
        self.api.stop()
        s = self.settings
        s.api_port, s.api_lan, s.api_all_networks, s.api_networks = (port, access.lan, access.all_networks,
                                                                     list(access.networks))
        self.api = self._make_api()
        self.api.start()
        return self.api.error

    def client_name(self, source: str) -> str:
        if source == "midi":
            return "MIDI"
        return self.api.names.get(source, "app") if source.startswith("api:") else source

    # ---- internals -------------------------------------------------------------------------------
    def _make_api(self) -> ApiServer:
        api = ApiServer(self.engine, self.settings.api_access, self.settings.api_port)
        api.on_clients = lambda clients: self.on_clients(clients)
        return api

    def _ma_status(self, st: Status):
        self.engine.emit("ma", {"state": st.state, "text": st.text, "pid": st.pid, "version": st.version})

    def _plugin_line(self, text: str):
        self.engine.plugin_line(text)

    def _tick(self):
        next_scan = time.monotonic() + MIDI_SCAN_INTERVAL
        n = 0
        while not self._stop.wait(TICK):
            n += 1
            try:
                self.engine.poll_keys()
                if n % COLOR_EVERY == 0:
                    self.engine.poll_colors()
            except Exception:
                pass
            # nothing may end this loop: it also drives the backlights, LED colours and MIDI re-plugging
            try:
                running = self.engine.plugin_running
                if running != self._plugin_was:
                    self._plugin_was = running
                    self.engine.emit("plugin", running)
            except Exception:
                pass
            if time.monotonic() >= next_scan:
                next_scan = time.monotonic() + MIDI_SCAN_INTERVAL
                try:
                    self.midi.refresh()
                except Exception:
                    pass
