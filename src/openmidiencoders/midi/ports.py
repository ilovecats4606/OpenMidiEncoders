"""MIDI input ports (mido with the python-rtmidi backend).

macOS: CoreMIDI keeps its list of sources current only for the thread that made the process's first MIDI call;
asked from another thread, it keeps showing the ports of that moment (a controller plugged in later never
appears). So on macOS every port call (listing, opening, closing) runs on one MIDI thread. Messages still arrive
on rtmidi's own callback thread."""
from __future__ import annotations

import queue
import sys
import threading
from typing import Callable

from .mapping import port_base

_calls: queue.Queue | None = None
_calls_lock = threading.Lock()


def _midi_thread():
    while True:
        fn, done, box = _calls.get()
        try:
            box.append((True, fn()))
        except BaseException as e:  # handed back to the caller
            box.append((False, e))
        done.set()


def midi_call(fn: Callable, timeout: float = 10.0):
    """fn() on the MIDI thread (macOS), or right here (elsewhere)."""
    global _calls
    if sys.platform != "darwin":
        return fn()
    with _calls_lock:
        if _calls is None:
            _calls = queue.Queue()
            threading.Thread(target=_midi_thread, name="midi-ports", daemon=True).start()
    done, box = threading.Event(), []
    _calls.put((fn, done, box))
    if not done.wait(timeout):
        raise TimeoutError("MIDI did not answer")
    ok, value = box[0]
    if not ok:
        raise value
    return value


def available() -> list[str]:
    try:
        import mido  # noqa: PLC0415

        return list(dict.fromkeys(midi_call(mido.get_input_names)))
    except Exception:
        return []


def resolve(chosen: str, present: list[str]) -> str | None:
    """The present port for a saved name: the same name, or the same device under a new number."""
    if chosen in present:
        return chosen
    return next((p for p in present if port_base(p) == port_base(chosen)), None)


class Inputs:
    """Keeps the chosen input ports open; each message goes to `on_message(port, msg)`.
    `refresh()` closes ports that were unplugged and opens chosen ones that came back."""

    def __init__(self, on_message: Callable[[str, object], None], on_closed: Callable[[str], None] = lambda p: None,
                 list_ports: Callable[[], list[str]] = available):
        self.on_message = on_message
        self.on_closed = on_closed
        self.list_ports = list_ports
        self.chosen: list[str] = []
        self.open_ports: dict[str, object] = {}  # present port name -> mido port
        self.errors: dict[str, str] = {}  # chosen name -> why it is not open
        self.lock = threading.Lock()

    def set_ports(self, names: list[str]):
        self.chosen = list(names)
        self.refresh()

    def refresh(self):
        present = self.list_ports()
        with self.lock:
            wanted = {}
            for name in self.chosen:
                p = resolve(name, present)
                if p:
                    wanted[p] = name
                else:
                    self.errors[name] = "not connected"
            for p in list(self.open_ports):
                if p not in wanted:
                    self._close(p)
            for p, name in wanted.items():
                if p in self.open_ports:
                    continue
                try:
                    import mido  # noqa: PLC0415

                    self.open_ports[p] = midi_call(
                        lambda p=p: mido.open_input(p, callback=lambda m, n=p: self.on_message(n, m)))
                    self.errors.pop(name, None)
                except Exception as e:  # used by another app
                    self.errors[name] = str(e) or "could not be opened"

    def is_open(self, name: str) -> bool:
        return any(port_base(p) == port_base(name) for p in self.open_ports)

    def _close(self, name: str):
        port = self.open_ports.pop(name, None)
        if port is not None:
            try:
                midi_call(port.close)
            except Exception:
                pass
            self.on_closed(name)

    def close(self):
        with self.lock:
            for name in list(self.open_ports):
                self._close(name)
