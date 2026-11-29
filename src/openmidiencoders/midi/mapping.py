"""MIDI bindings: which MIDI message does which action, and how its value is read."""
from __future__ import annotations

import re
import uuid
from dataclasses import asdict, dataclass, field

from .. import controls

# mode -> (label, kinds of action input it suits)
MODES = {
    "note": ("Note on / off", "button"),
    "cc_button": ("CC on / off", "button"),  # > 0 pressed, 0 released
    "twos": ("Relative: 1 up, 127 down", "relative"),  # 1..63 up, 127..65 down
    "offset": ("Relative: 65 up, 63 down", "relative"),  # 64 = no change
    "sign": ("Relative: 1 up, 65 down", "relative"),  # 1..63 up, 65..127 down
    "knob": ("Knob 0–127, turns by the change", "relative"),
    "step_up": ("One step up per message", "relative"),
    "step_down": ("One step down per message", "relative"),
    "absolute": ("Position 0–127", "absolute"),  # pitch bend: 0..16383
}


def same_port(a: str, b: str) -> bool:
    """Windows numbers MIDI ports ("nanoKONTROL2 1"); the number can change when a device is plugged
    in again, so a port also matches by its name without the number."""
    return a == b or port_base(a) == port_base(b)


def port_base(name: str) -> str:
    return re.sub(r" \d+$", "", name)


def modes_for(action_input: str) -> list[str]:
    return [m for m, (_, kind) in MODES.items() if kind == action_input]


@dataclass
class Binding:
    action: str  # action id, see controls.py
    message: str  # note | cc | pitchbend
    number: int = 0  # note or controller number
    channel: int = 0  # 1..16, 0 = any channel
    mode: str = "note"
    port: str = ""  # input port name, "" = any port
    scale: float = 1.0  # detents per step (relative modes)
    enabled: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:8])

    def describe(self) -> str:
        ch = f"ch {self.channel}" if self.channel else "any channel"
        what = {"note": f"Note {self.number}", "cc": f"CC {self.number}", "pitchbend": "Pitch bend"}[self.message]
        return f"{what} · {ch}"

    def matches(self, port: str, msg) -> bool:
        if not self.enabled or (self.port and not same_port(port, self.port)):
            return False
        if self.channel and getattr(msg, "channel", -1) != self.channel - 1:
            return False
        t = msg.type
        if self.message == "note":
            return t in ("note_on", "note_off") and msg.note == self.number
        if self.message == "cc":
            return t == "control_change" and msg.control == self.number
        return self.message == "pitchbend" and t == "pitchwheel"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Binding:
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        return cls(**known)


def _value(msg) -> tuple[int, int]:
    """(value, maximum) of a message: velocity, controller value or pitch bend (0..16383)."""
    if msg.type == "pitchwheel":
        return msg.pitch + 8192, 16383
    if msg.type == "control_change":
        return msg.value, 127
    return (msg.velocity if msg.type == "note_on" else 0), 127


class Router:
    """Applies MIDI messages to the engine through the bindings. Also does MIDI learn."""

    SOURCE = "midi"

    def __init__(self, engine, bindings: list[Binding] | None = None):
        self.engine = engine
        self.bindings: list[Binding] = bindings if bindings is not None else []  # shared with Settings
        self.knob_last: dict[str, int] = {}  # binding id -> last absolute value (knob mode)
        self.remainder: dict[str, float] = {}  # binding id -> fractional detents (scale)
        self.learning = None  # callback(port, msg): set while a mapping is being learned
        self.on_message = None  # monitor callback(port, msg, used_by)

    def handle(self, port: str, msg):
        if msg.type not in ("note_on", "note_off", "control_change", "pitchwheel"):
            return
        learning = self.learning
        if learning is not None:  # while learning, messages only go to the learn dialog
            learning(port, msg)
            return
        used = [b for b in self.bindings if b.matches(port, msg)]
        for b in used:
            try:
                self.apply(b, msg)
            except ValueError:
                pass  # e.g. a key that needs the plugin while it is not running
        if self.on_message:
            self.on_message(port, msg, used)

    def apply(self, b: Binding, msg):
        value, top = _value(msg)
        e, src = self.engine, self.SOURCE
        if b.mode in ("note", "cc_button"):
            if value > 0:
                e.press(src, b.action)
            else:
                e.release(src, b.action)
            return
        if b.mode == "absolute":
            e.set(src, b.action, value / top)
            return
        steps = 0
        if b.mode == "twos":
            steps = value - 128 if value >= 64 else value
        elif b.mode == "offset":
            steps = value - 64
        elif b.mode == "sign":
            steps = -(value - 64) if value > 64 else value
        elif b.mode == "knob":
            last = self.knob_last.get(b.id)
            self.knob_last[b.id] = value
            steps = 0 if last is None else value - last
        elif b.mode in ("step_up", "step_down"):
            if value == 0:  # note off / button release
                return
            steps = 1 if b.mode == "step_up" else -1
        clicks = steps * b.scale + self.remainder.get(b.id, 0.0)
        whole = int(clicks)
        self.remainder[b.id] = clicks - whole
        if whole:
            e.turn(src, b.action, whole)


def guess(action_id: str, port: str, msg) -> Binding:
    """A binding for the first message seen while learning. The mode is a best guess from one message;
    it can be changed afterwards."""
    a = controls.parse(action_id)
    ch = msg.channel + 1 if hasattr(msg, "channel") else 0
    if msg.type == "pitchwheel":
        return Binding(a.id, "pitchbend", 0, ch, "absolute" if a.input == "absolute" else "knob", port)
    if msg.type in ("note_on", "note_off"):
        mode = {"button": "note", "relative": "step_up", "absolute": "absolute"}[a.input]
        return Binding(a.id, "note", msg.note, ch, mode, port)
    v = msg.value
    if a.input == "button":
        mode = "cc_button"
    elif a.input == "absolute":
        mode = "absolute"
    elif 1 <= v <= 15 or 113 <= v <= 127:
        mode = "twos"  # a small step either way: a relative encoder
    elif 49 <= v <= 79:
        mode = "offset"
    else:
        mode = "knob"
    return Binding(a.id, "cc", msg.control, ch, mode, port)
