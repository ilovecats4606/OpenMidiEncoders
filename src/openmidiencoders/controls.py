"""The actions OpenMidiEncoders can perform in grandMA3.

Every input (a MIDI binding, a commandPad button, the API) names an action by id:

    key:STORE              console key (press / release)          hardware input (DB::HWKeyEntry)
    key:MA1, key:MA2       the two MA keys (key:MA = key:MA1)     hardware input; both + Pause = desk lock
    key:X1 .. key:X16      X keys = executors 291-298, 191-198     like execkey; with MA or Xkeys held the key (MA + X1 = Clone)
    encoder:1:inner        dual encoder ring (turn)                hardware input (DB::HWEncoderEntry)
    encoder:1:key          inner knob pressed (press / release)    hardware input (key ENCODER_INSIDE1)
    encoder:1:outerkey     the dual encoder key (press / release)  hardware input (key ENCODER_OUTSIDE1)
    wheel                  level wheel (turn)                      hardware input (WheelMaster)
    knob:301               executor knob (turn)                    hardware input (Executor encoder)
    knob:special:5         special executor knob, 5 = Grand knob   hardware input (Executor encoder)
    fader:201              executor fader (set 0..1)               plugin (Lua SetFader)
    fader:special:1        special executor fader (1, 2 = master faders XFade1/2)    plugin
                           a fader touched / let go (touch)        grandMA3's touch frame (agent, MA's UI thread)
    execkey:201            executor key (press / release)          executor button: MA's own key step (agent), as
                                                                   a console's button; without it the plugin

Key codes are grandMA3 2.5.1.1's Enums.VirtualKeyCode (checked against MA in tests/fixtures).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

KEY_CODES = {
    # A console has two MA keys. grandMA3 onPC has only MA2, so both press MA2 (the plugin points MA1 key
    # functions at MA2); the engine still tells them apart for MA + MA + Pause (desk lock).
    "MA1": 2, "MA2": 2,
    "PREV": 3, "NEXT": 4, "SET": 5, "UP": 6, "SELFIX": 7, "DOWN": 8, "MENU": 9, "HIGHLIGHT": 10,
    "SOLO": 11, "FREEZE": 12, "PREVIEW": 13, "BLIND": 14, "XKEYS": 15, "PAGE_UP": 16, "PAGE_DOWN": 17,
    "LIST": 18, "X1": 19, "X2": 20, "X3": 21, "X4": 22, "X5": 23, "X6": 24, "X7": 25, "X8": 26,
    "X9": 27, "X10": 28, "X11": 29, "X12": 30, "X13": 31, "X14": 32, "X15": 33, "X16": 34,
    "DEF_GO": 37, "DEF_PAUSE": 38, "DEF_GOBACK": 39, "PAUSE": 40, "GOBACK": 41, "GO": 42, "LEARN": 43,
    "GOBACKFAST": 44, "GOFAST": 45, "ON": 46, "OFF": 47, "MOVE": 48, "COPY": 49, "DELETE": 50,
    "ALIGN": 51, "STOMP": 52, "HELP": 53, "SELECT": 54, "GOTO": 55, "FIXTURE": 56, "CHANNEL": 57,
    "GROUP": 58, "SEQUENCE": 59, "CUE": 60, "PRESET": 61, "EDIT": 62, "ASSIGN": 63, "TIME": 64,
    "UPDATE": 65, "STORE": 66, "NUM0": 67, "NUM1": 68, "NUM2": 69, "NUM3": 70, "NUM4": 71, "NUM5": 72,
    "NUM6": 73, "NUM7": 74, "NUM8": 75, "NUM9": 76, "PLUS": 77, "THRU": 78, "MINUS": 79, "DOT": 80,
    "IF": 81, "AT": 82, "SLASH": 83, "PLEASE": 84, "FULL": 85, "OOPS": 86, "CLEAR": 87, "ESC": 88,
    "USER1": 99, "USER2": 100,
}
ENCODER_INSIDE1 = 89  # ENCODER_INSIDEn = 89 + 2(n-1), ENCODER_OUTSIDEn = 90 + 2(n-1)
ENCODER_KEYS = range(89, 99)
ALIASES = {"MA": "MA1"}

# On a console the X keys are executors (grandMA3 help: "All Xkeys behave like executors"): X1-X8 are
# executors 291-298, X9-X16 are 191-198; with MA held they give their printed function (MA + X1 = Clone).
X_KEY_EXECUTORS = {f"X{n}": 290 + n if n <= 8 else 182 + n for n in range(1, 17)}
EXECUTOR_KEY = 144  # Enums.VirtualKeyCode.EXECUTOR: the "Executor" keyword key (not on the wing)
EXEC_BUTTON = 35  # Enums.VirtualKeyCode.EXEC: a console's executor button (with its executor number)
SPECIAL_TOUCH_BIT = 390  # touch frame bits: executor - 101 (101-490), then the special executors from 390

# Keys with a DoublePress function in grandMA3's virtual_keys.xml (Menu = SaveShow, Prvw = Preview Toggle,
# Help = HelpOverlay). Like a console driver, the engine sends their quick second press as KEY_DOUBLE.
DOUBLE_PRESS_KEYS = ("MENU", "PREVIEW", "HELP")

# Enums.EncoderType
WHEEL_MASTER, INSIDE1, EXECUTOR_ENCODER = 0, 5, 16

# detents per revolution the console drivers report (MA's own step sizes)
ENCODER_RESOLUTION = 24
KNOB_RESOLUTION = 24
WHEEL_RESOLUTION = 256  # hardware_configurations.xml: EncoderDefinition Type="WheelMaster" Resolution="256"

KEY_LABELS = {
    "MA1": "MA (1)", "MA2": "MA (2)", "PAGE_UP": "Page +", "PAGE_DOWN": "Page -", "DEF_GO": "Go+ (large)", "DEF_PAUSE": "Pause (large)",
    "DEF_GOBACK": "Go- (large)", "GO": "Go+", "GOBACK": "Go-", "GOBACKFAST": "<<<", "GOFAST": ">>>",
    "HIGHLIGHT": "Highlt", "PREVIEW": "Prvw", "SELFIX": "SelFix", "XKEYS": "Xkeys", "USER1": "U1", "USER2": "U2",
    "OOPS": "Oops", "PLUS": "+", "MINUS": "-", "DOT": ".", "SLASH": "/", "THRU": "Thru", "SEQUENCE": "Sequ",
}


@dataclass(frozen=True)
class Action:
    id: str
    kind: str  # key | encoder | encoder_key | wheel | knob | fader | execkey | bar (an encoder bar button)
    label: str
    group: str
    code: int = 0  # VirtualKeyCode (keys, encoder keys)
    encoder: int = 0  # 1..5
    ring: str = ""  # inner | outer (encoder turns)
    executor: int = 0  # 101..499
    special: int = 0  # special executor number

    @property
    def input(self) -> str:
        """What the action takes: 'button' (press/release), 'relative' (detents) or 'absolute' (0..1)."""
        return {"key": "button", "encoder_key": "button", "execkey": "button", "bar": "button",
                "encoder": "relative", "wheel": "relative", "knob": "relative", "fader": "absolute"}[self.kind]


# grandMA3's encoder bar (the plugin selects these; see ma/plugin.py for the layers of each group)
LAYER_GROUPS = {"values": "Values and Timings", "phaser": "Phaser Overall", "steps": "Phaser Steps"}
_LAYER_NAMES = {n.lower(): n for n in ("Absolute", "Relative", "Fade", "Delay", "Speed", "SpeedMaster", "Phase",
                                       "Measure", "NShot", "Accel", "Decel", "Transition", "Width")}


def key_label(name: str) -> str:
    if name in KEY_LABELS:
        return KEY_LABELS[name]
    if name.startswith("NUM"):
        return name[3:]
    return name.capitalize() if not re.fullmatch(r"X\d+", name) else name


def _executor(n: str) -> int:
    v = int(n)
    if not 101 <= v <= 499 or v % 100 == 0:
        raise ValueError(f"executor {v} out of range (101..499)")
    return v


def parse(action_id: str) -> Action:
    """Action id -> Action (ValueError if it is not one)."""
    p = action_id.strip().split(":")
    kind = p[0].lower()
    if kind == "key" and len(p) == 2 and ALIASES.get(p[1].upper(), p[1].upper()) in KEY_CODES:
        name = ALIASES.get(p[1].upper(), p[1].upper())
        return Action(f"key:{name}", "key", key_label(name), "Keys", code=KEY_CODES[name],
                      executor=X_KEY_EXECUTORS.get(name, 0))
    if kind == "encoder" and len(p) == 3 and p[1] in "12345" and len(p[1]) == 1:
        n = int(p[1])
        if p[2] in ("inner", "outer"):
            return Action(f"encoder:{n}:{p[2]}", "encoder", f"Encoder {n} {p[2]} ring", "Encoders", encoder=n, ring=p[2])
        if p[2] == "key":
            return Action(f"encoder:{n}:key", "encoder_key", f"Encoder {n} inner key (press the knob)", "Encoders",
                          code=ENCODER_INSIDE1 + 2 * (n - 1), encoder=n, ring="inner")
        if p[2] == "outerkey":
            return Action(f"encoder:{n}:outerkey", "encoder_key", f"Encoder {n} key (round key)", "Encoders",
                          code=ENCODER_INSIDE1 + 2 * (n - 1) + 1, encoder=n, ring="outer")
    if kind == "featuregroup" and len(p) == 2 and p[1].isdigit() and 1 <= int(p[1]) <= 20:
        return Action(f"featuregroup:{int(p[1])}", "bar", f"Feature group {int(p[1])}", "Encoder bar",
                      special=int(p[1]))
    if kind == "layergroup" and len(p) == 2 and p[1].lower() in LAYER_GROUPS:
        g = p[1].lower()
        return Action(f"layergroup:{g}", "bar", LAYER_GROUPS[g], "Encoder bar", special=list(LAYER_GROUPS).index(g))
    if kind == "encoderpage" and len(p) == 2 and (p[1].lower() in ("next", "prev") or
                                                    (p[1].isdigit() and 1 <= int(p[1]) <= 20)):
        v = p[1].lower()
        label = {"next": "Next encoder page", "prev": "Previous encoder page"}.get(v, f"Encoder page {v}")
        return Action(f"encoderpage:{v}", "bar", label, "Encoder bar")
    if kind == "layer" and len(p) == 2 and p[1].lower() in _LAYER_NAMES:
        name = _LAYER_NAMES[p[1].lower()]
        return Action(f"layer:{name}", "bar", f"Layer {name}", "Encoder bar")
    if kind == "wheel" and len(p) == 1:
        return Action("wheel", "wheel", "Level wheel", "Encoders")
    if kind in ("knob", "fader") and len(p) == 3 and p[1] == "special":
        n = int(p[2])
        if not 1 <= n <= 20:
            raise ValueError(f"special executor {n} out of range")
        what = {(1, "fader"): "Master fader 1 (XFade1)", (2, "fader"): "Master fader 2 (XFade2)",
                (5, "knob"): "Grand knob"}.get((n, kind), f"Special executor {n} {kind}")
        return Action(f"{kind}:special:{n}", kind, what, "Faders" if kind == "fader" else "Knobs", special=n)
    if kind in ("knob", "fader", "execkey") and len(p) == 2 and p[1].isdigit():
        e = _executor(p[1])
        label = {"knob": f"Executor {e} knob", "fader": f"Executor {e} fader", "execkey": f"Executor {e} key"}[kind]
        group = {"knob": "Knobs", "fader": "Faders", "execkey": "Executor keys"}[kind]
        return Action(f"{kind}:{e}", kind, label, group, executor=e)
    raise ValueError(f"unknown action {action_id!r}")


def catalogue() -> list[Action]:
    """Every action the GUI offers, grouped."""
    ids = [f"key:{k}" for k in KEY_CODES]
    for n in range(1, 6):
        ids += [f"encoder:{n}:inner", f"encoder:{n}:outer", f"encoder:{n}:key", f"encoder:{n}:outerkey"]
    ids.append("wheel")
    ids += [f"knob:{e}" for e in [*range(401, 411), *range(301, 311), *range(291, 299)]]
    ids.append("knob:special:5")
    ids += [f"fader:{e}" for e in range(201, 211)]
    ids += ["fader:special:1", "fader:special:2"]
    ids += [f"execkey:{e}" for e in [*range(101, 111), *range(201, 211), *range(301, 311), *range(401, 411)]]
    ids += [f"featuregroup:{n}" for n in range(1, 10)] + [f"layergroup:{g}" for g in LAYER_GROUPS]
    ids += [f"layer:{n}" for n in _LAYER_NAMES.values()] + ["encoderpage:next", "encoderpage:prev"]
    return [parse(i) for i in ids]
