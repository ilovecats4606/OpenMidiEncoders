"""The engine: actions from every source (MIDI, API clients such as commandPad, the GUI) become grandMA3
input, and grandMA3's state (fader positions, LED colours, key backlights) comes back to the listeners.

It sends keys the way a console driver does:
* a key held from two sources is pressed once and released when the last one lets go (also the two MA
  keys, which are one key on grandMA3 onPC)
* executor keys, and the X keys (executors 291-298 / 191-198 on a console), are executor buttons: the agent
  hands them to grandMA3's own hardware key step, which decides like for a console's button whether the key
  runs its executor (Go+, Flash, ...) or goes to the command line (Copy X1 X2, Move, Store, Delete, Assign ...).
  An X key with MA or Xkeys held is the key itself (MA + X1 = Clone). Without that step (another grandMA3
  build) the plugin presses the executor, and a waiting command gets "Executor 291" + Please.
* a quick second press of Menu, Prvw or Help is a double press (state 3: Menu twice = save the show)
* MA + MA + Pause toggles the desk lock; onPC has a single MA key, so the engine recognises its two MA
  keys itself and has the plugin toggle the lock (an app can turn this off for its own presses)
* turning a dual encoder while one of its keys is held is a "pressed" turn (MA's faster press-and-turn),
  and the key's release then tells MA it was used for turning (state 4), so MA does not open its calculator
* a finger on a fader shows grandMA3's white touch frame around the executor, as a console fader does
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from . import controls, keylights
from .controls import Action
from .ma.plugin import Report, parse_report

KEY_PRESS, KEY_RELEASE, KEY_DOUBLE, KEY_RELEASE_USED = 1, 0, 3, 4  # DB::HWKeyEntry states
DOUBLE_PRESS_TIME = 0.4  # s between two presses of a key with a double press function
DOUBLE_PRESS_CODES = {controls.KEY_CODES[k] for k in controls.DOUBLE_PRESS_KEYS}
PLUGIN_TIMEOUT = 3.0  # s without a report = the plugin is not running
ECHO_WINDOW = 0.4  # s: a fader position MA reports right after a source set it is not sent back to that source

Listener = Callable[[str, object], None]


class Engine:
    def __init__(self, injector, faders, clock: Callable[[], float] = time.monotonic):
        self.injector = injector  # .post(events) -> 'ok' | error, .colors(items), .encoder_leds(), .status
        self.faders = faders  # .set('f 201' | 'sf 1', percent)
        self.clock = clock
        self.lock = threading.RLock()
        self.listeners: list[Listener] = []
        self.holders: dict[str, set[str]] = {}  # action id -> sources holding it
        self.touches: dict[str, set[str]] = {}  # fader action id -> sources touching it (touch frame)
        self.used: dict[str, bool] = {}  # encoder key action id -> turned while held
        self.codes_down: dict[int, int] = {}  # VirtualKeyCode -> actions holding it (MA1 + MA2 share one)
        self.last_press: dict[int, float] = {}  # VirtualKeyCode -> time of its last single press
        self.swallowed: set[str] = set()  # held actions whose release must not reach grandMA3 (desk lock)
        self.no_desk_lock: set[str] = set()  # sources whose MA + MA + Pause is just keys
        self.exec_modes: dict[str, str] = {}  # held executor / X key -> how its press went: button | exec | name | key
        self.ma_down_in_ma = False  # grandMA3's MA key is down (also from its own keyboard shortcut)
        self.keys: dict[str, str] = {}  # key backlights: key name -> "on"
        self.report = Report()
        self.report_time = -1e9
        self.fader_values: dict[str, float] = {}  # 'fader:201' / 'fader:special:1' -> 0..1 as MA reports
        self.fader_inputs: dict[str, tuple[float, str]] = {}  # action id -> (time, source) of the last set
        self.colors: dict = {"faders": {}, "encoders": {}}
        self.encoder_bar: dict | None = None  # grandMA3's encoder bar as the plugin reports it
        self.errors = 0
        self.last_error = ""

    # ---- listeners -------------------------------------------------------------------------------
    def subscribe(self, listener: Listener):
        self.listeners.append(listener)

    def unsubscribe(self, listener: Listener):
        if listener in self.listeners:
            self.listeners.remove(listener)

    def emit(self, event: str, payload):
        for listener in list(self.listeners):
            try:
                listener(event, payload)
            except Exception:
                pass

    # ---- input -----------------------------------------------------------------------------------
    def press(self, source: str, action_id: str) -> bool:
        return self._button(source, controls.parse(action_id), True)

    def release(self, source: str, action_id: str) -> bool:
        return self._button(source, controls.parse(action_id), False)

    def turn(self, source: str, action_id: str, clicks: int) -> bool:
        a = controls.parse(action_id)
        clicks = int(clicks)
        if a.input != "relative":
            raise ValueError(f"{a.id} cannot be turned")
        if not clicks:
            return True
        with self.lock:
            if a.kind == "encoder":
                event = ["t", controls.INSIDE1 + 2 * (a.encoder - 1) + (a.ring == "outer"), clicks,
                         controls.ENCODER_RESOLUTION, self._encoder_held(a.encoder)]
            elif a.kind == "wheel":
                event = ["t", controls.WHEEL_MASTER, clicks, controls.WHEEL_RESOLUTION, False]
            else:  # knob: the executor encoder, named like the console driver names it
                event = ["t", controls.EXECUTOR_ENCODER, clicks, controls.KNOB_RESOLUTION, False, a.executor, a.special]
            ok = self._post([event])
        if ok:
            self.emit("activity", (source, a.id, f"turn {clicks:+d}"))
        return ok

    def set(self, source: str, action_id: str, value: float) -> bool:
        a = controls.parse(action_id)
        if a.input != "absolute":
            raise ValueError(f"{a.id} takes press/release or turns, not a value")
        percent = round(max(0.0, min(1.0, float(value))) * 100, 2)
        with self.lock:
            self.fader_inputs[a.id] = (self.clock(), source)
        self.faders.set(f"sf {a.special}" if a.special else f"f {a.executor}", percent)
        self.emit("activity", (source, a.id, f"{percent:.1f} %"))
        return True

    def touch(self, source: str, action_id: str, down: bool) -> bool:
        """A finger on / off a fader: grandMA3 shows its white touch frame around the executor, as for a
        touched console fader, while any source touches it. Only the frame: the fader moves with set()."""
        a = controls.parse(action_id)
        if a.kind != "fader":
            raise ValueError(f"{a.id} is not a fader")
        bit = controls.SPECIAL_TOUCH_BIT + a.special - 1 if a.special else a.executor - 101
        with self.lock:
            holders = self.touches.setdefault(a.id, set())
            if down == (source in holders):
                return True
            (holders.add if down else holders.discard)(source)
            if len(holders) != (1 if down else 0):
                return True  # touched from another source as well
            # cosmetic: a frame that cannot be shown (grandMA3 not connected) is not an input error
            return self.injector.post([["f", bit, 1 if down else 0]]) == "ok"

    def set_desk_lock(self, source: str, on: bool):
        """Whether MA + MA + Pause from this source locks the desk (default) or just sends the keys."""
        with self.lock:
            (self.no_desk_lock.discard if on else self.no_desk_lock.add)(source)

    def release_source(self, source: str):
        """A source went away (an API client disconnected, a MIDI port closed): release what it held."""
        with self.lock:
            self.no_desk_lock.discard(source)
            held = [aid for aid, s in self.holders.items() if source in s]
            touched = [aid for aid, s in self.touches.items() if source in s]
        for aid in held:
            self._button(source, controls.parse(aid), False)
        for aid in touched:
            self.touch(source, aid, False)

    def _button(self, source: str, a: Action, down: bool) -> bool:
        if a.input != "button":
            raise ValueError(f"{a.id} is not a key")
        with self.lock:
            holders = self.holders.setdefault(a.id, set())
            if down:
                if source in holders:
                    return True
                holders.add(source)
                if len(holders) > 1:
                    return True  # already down from another source
                if (a.id == "key:PAUSE" and source not in self.no_desk_lock
                        and self.holders.get("key:MA1") and self.holders.get("key:MA2")):
                    self.swallowed.add(a.id)
                    return self._desk_lock(source)
                if a.kind == "encoder_key":
                    self.used[a.id] = False
                if a.kind == "bar":  # an encoder bar button: the plugin selects it in grandMA3, on the press
                    holders.discard(source)
                    return self._bar(source, a)
                try:
                    ok = self._executor_key(a, True) if a.executor else self._key(a.code, True)
                except ValueError:
                    holders.discard(source)  # refused: not held, so the next press is a press again
                    raise
            else:
                if source not in holders:
                    return True
                holders.discard(source)
                if holders:
                    return True  # still held elsewhere
                if a.id in self.swallowed:
                    self.swallowed.discard(a.id)
                    return True
                if a.executor:
                    ok = self._executor_key(a, False)
                else:
                    ok = self._key(a.code, False, used=self.used.pop(a.id, False))
        if ok:
            self.emit("activity", (source, a.id, "press" if down else "release"))
        return ok

    def _executor_key(self, a: Action, down: bool) -> bool:
        """An executor's key, as on a console: an executor button that grandMA3's own key step handles (the
        executor's key function, or the executor for the command line). Without the agent's executor buttons
        the plugin presses the executor, and a waiting command is completed with "Executor <n>" + Please."""
        if down:
            if a.code and (self.codes_down.get(controls.KEY_CODES["MA2"]) or self.ma_down_in_ma
                           or self.codes_down.get(controls.KEY_CODES["XKEYS"])):
                mode = "key"  # MA + X1 = Clone, Xkeys + X1 = XKey 1
            elif getattr(self.injector.status, "exec_keys", False):
                mode = "button"
            elif not self.plugin_running:
                return self._needs_plugin("Executor keys and X keys need the OpenMidiEncoders plugin in grandMA3")
            else:
                mode = "name" if self.report.command else "exec"
            self.exec_modes[a.id] = mode
        else:
            mode = self.exec_modes.pop(a.id, "")
        if mode == "key":
            return self._key(a.code, down)
        if mode == "button":
            return self._post([["x", a.code or controls.EXEC_BUTTON, KEY_PRESS if down else KEY_RELEASE, a.executor]])
        if mode == "name":  # "Executor 291" + Please after the waiting command, with grandMA3's own keys
            if not down:
                return True
            keys = [controls.EXECUTOR_KEY, *(controls.KEY_CODES[f"NUM{d}"] for d in str(a.executor)),
                    controls.KEY_CODES["PLEASE"]]
            return self._post([["k", k, s] for k in keys for s in (KEY_PRESS, KEY_RELEASE)])
        if mode == "exec":
            self.faders.command(f"{'press' if down else 'unpress'} {a.executor}")
            return True
        return False

    def _key(self, code: int, down: bool, used: bool = False) -> bool:
        """One key event for grandMA3 per VirtualKeyCode, whichever action holds it."""
        n = self.codes_down.get(code, 0)
        if down:
            self.codes_down[code] = n + 1
            if n:
                return True
            state = KEY_PRESS
            if code in DOUBLE_PRESS_CODES:
                now = self.clock()
                if now - self.last_press.pop(code, -1e9) < DOUBLE_PRESS_TIME:
                    state = KEY_DOUBLE
                else:
                    self.last_press[code] = now
            return self._post([["k", code, state]])
        if n > 1:
            self.codes_down[code] = n - 1
            return True
        self.codes_down.pop(code, None)
        return self._post([["k", code, KEY_RELEASE_USED if used else KEY_RELEASE]])

    def _bar(self, source: str, a: Action) -> bool:
        """grandMA3's encoder bar: a feature group tab, a layer group or a layer, selected by the plugin."""
        if not self.plugin_running:
            return self._needs_plugin("The encoder bar needs the OpenMidiEncoders plugin in grandMA3")
        kind, _, value = a.id.partition(":")
        if kind == "encoderpage":  # the active feature group's encoder pages, as grandMA3's "Gobo 1 of 2" cell
            bar = self.encoder_bar or {}
            bank, page, pages = bar.get("bank", 0), bar.get("page", 0), bar.get("pages", 0)
            if not bank or pages < 1:
                raise ValueError("grandMA3 has no encoder pages to choose from (select fixtures first)")
            n = (page % pages + 1 if value == "next" else (page - 2) % pages + 1 if value == "prev"
                 else min(int(value), pages))
            self.faders.command(f"ep {bank} {n}")
        else:
            self.faders.command({"featuregroup": f"fg {value}", "layergroup": f"lg {a.special}",
                                 "layer": f"ly {value}"}[kind])
        self.emit("activity", (source, a.id, "select"))
        return True

    def _desk_lock(self, source: str) -> bool:
        """MA + MA + Pause. grandMA3 onPC has one MA key, so the plugin toggles the lock (keyboard Pause)."""
        if not self.plugin_running:
            return self._needs_plugin("The desk lock (MA + MA + Pause) needs the OpenMidiEncoders plugin in grandMA3")
        self.faders.command("lock")
        self.emit("activity", (source, "key:PAUSE", "desk lock"))
        return True

    def _needs_plugin(self, text: str) -> bool:
        """Shown in the window (notice) and answered to the source (an app gets it as 'rejected')."""
        self.emit("notice", text)
        raise ValueError(text)

    def _encoder_held(self, n: int) -> bool:
        held = False
        for ring in ("key", "outerkey"):
            aid = f"encoder:{n}:{ring}"
            if self.holders.get(aid):
                held = True
                self.used[aid] = True
        return held

    def _post(self, events: list) -> bool:
        result = self.injector.post(events)
        if result == "ok":
            return True
        self.errors += 1
        self.last_error = str(result)
        self.emit("error", self.last_error)
        return False

    def held(self) -> dict[str, list[str]]:
        with self.lock:
            return {k: sorted(v) for k, v in self.holders.items() if v}

    # ---- grandMA3 state --------------------------------------------------------------------------
    def plugin_line(self, text: str):
        report = parse_report(text)
        if report is None:
            return
        now = self.clock()
        changed = {}
        with self.lock:
            self.report, self.report_time = report, now
            values = {f"fader:{e}": v for e, v in report.faders.items()}
            values.update({f"fader:special:{n}": v for n, v in report.specials.items() if n in (1, 2)})
            for aid, v in values.items():  # None: no executor there (deleted, unassigned, never assigned)
                if aid in self.fader_values and self.fader_values[aid] == v:
                    continue
                self.fader_values[aid] = changed[aid] = v
            bar_changed = report.encoder_bar is not None and report.encoder_bar != self.encoder_bar
            if bar_changed:
                self.encoder_bar = report.encoder_bar
        if changed:
            self.emit("faders", changed)
        if bar_changed:
            self.emit("encoderbar", self.encoder_bar)

    def is_echo(self, action_id: str, source: str) -> bool:
        """Is this fader report most likely `source`'s own move coming back from grandMA3?"""
        t, who = self.fader_inputs.get(action_id, (-1e9, ""))
        return who == source and self.clock() - t < ECHO_WINDOW

    def poll_keys(self) -> bool:
        """Reads grandMA3's key state; emits 'keys' (the backlights) when they changed."""
        st = self.injector.key_states() if self.injector.status.ready else None
        if st is None:
            lit = {}
        else:
            with self.lock:
                held = {aid[4:] for aid, s in self.holders.items() if s and aid.startswith("key:")}
            lit = keylights.backlights(set(st["pressed"]), set(st["active"]), held)
            self.ma_down_in_ma = keylights.MA_CODE in st["pressed"]
        with self.lock:
            changed = lit != self.keys
            self.keys = lit
        if changed:
            self.emit("keys", lit)
        return st is not None

    @property
    def plugin_running(self) -> bool:
        return self.clock() - self.report_time < PLUGIN_TIMEOUT

    def color_items(self) -> list[tuple[str, dict]]:
        """What to ask the agent for: the wing's fader executors 201-210, the master faders and the X keys'
        executors."""
        r = self.report
        items = []
        # each fader's / X key's own executor: a fixed executor stays on its fader when the page changes
        if r.page:
            items += [(f"fader:{e}", {"path": r.executor_path(e), "kind": "exec"}) for e in range(201, 211)]
        if r.specials_path:
            items += [(f"fader:special:{n}", {"path": [*r.specials_path, n], "kind": "special"}) for n in (1, 2)]
        if r.page:
            items += [(f"key:{k}", {"path": r.executor_path(e), "kind": "exec"})
                      for k, e in controls.X_KEY_EXECUTORS.items()]
        return items

    def poll_colors(self) -> bool:
        """Reads the LED colours MA computes; emits 'colors' when they changed. Returns True if read."""
        if not self.injector.status.ready:
            return False
        items = self.color_items()
        new = {"faders": {}, "encoders": {}, "keys": {}}
        if items:
            result = self.injector.colors([i for _, i in items])
            if isinstance(result, list):
                for (aid, _), c in zip(items, result):
                    # None: no executor (LED off); 0: executor without an object (off); -1: not readable
                    color = "unknown" if c == -1 else (f"#{c:06x}" if c else None)
                    if aid.startswith("key:"):
                        new["keys"][aid[4:]] = color
                    else:
                        new["faders"][aid] = color
        leds = self.injector.encoder_leds()
        if isinstance(leds, list) and len(leds) == 10:
            for n in range(1, 6):
                inner, outer = leds[2 * n - 2], leds[2 * n - 1]
                new["encoders"][str(n)] = {"inner": f"#{inner:06x}" if inner else None,
                                          "outer": f"#{outer:06x}" if outer else None}
        with self.lock:
            changed = new != self.colors
            self.colors = new
        if changed:
            self.emit("colors", new)
        return True

    def snapshot(self) -> dict:
        with self.lock:
            st = self.injector.status
            return {
                "ma": {"state": st.state, "text": st.text, "pid": st.pid, "version": st.version},
                "plugin": {"running": self.plugin_running, "version": self.report.version},
                "faders": dict(self.fader_values),
                "colors": self.colors,
                "keys": dict(self.keys),
                "encoderBar": self.encoder_bar,
            }
