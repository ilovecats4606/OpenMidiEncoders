"""The OpenMidiEncoders plugin inside grandMA3: install, fader commands (inbox) and its report.

Both ways are small files in <gma3_library>/OpenMidiEncoders: the app appends lines to inbox.txt (the
plugin takes it every 30 ms), the plugin writes its report to report.txt (the app reads it every 15 ms)."""
from __future__ import annotations

import os
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

PLUGIN_DIR = Path(__file__).with_name("plugin")
PLUGIN_FILES = ("OpenMidiEncoders.xml", "OpenMidiEncoders.lua")
IMPORT_COMMAND = 'Import Plugin Library "OpenMidiEncoders.xml" At Plugin "OpenMidiEncoders"'  # into the first free slot
START_COMMAND = 'Plugin "OpenMidiEncoders"'


def library_dir() -> Path:
    """grandMA3's user library (GetPath(Enums.PathType.Library) in grandMA3)."""
    if sys.platform == "darwin":
        return Path.home() / "MALightingTechnology" / "gma3_library"
    return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "MALightingTechnology" / "gma3_library"


def install(library: Path | None = None) -> Path:
    """Copy the plugin into grandMA3's user plugin library (then it can be imported into a show)."""
    lib = library or library_dir()
    dest = lib / "datapools" / "plugins"
    dest.mkdir(parents=True, exist_ok=True)
    (lib / "OpenMidiEncoders").mkdir(parents=True, exist_ok=True)  # the plugin's inbox folder
    for name in PLUGIN_FILES:
        shutil.copy2(PLUGIN_DIR / name, dest / name)
    return dest


def installed(library: Path | None = None) -> bool:
    dest = (library or library_dir()) / "datapools" / "plugins"
    return all((dest / n).exists() and (dest / n).read_bytes() == (PLUGIN_DIR / n).read_bytes() for n in PLUGIN_FILES)


@dataclass
class Report:
    """What the plugin reports: page, fader positions (0..1, None = no executor), special executors."""
    version: str = ""
    page: list[int] = field(default_factory=list)  # 1-based child indices from Root
    specials_path: list[int] = field(default_factory=list)
    faders: dict[int, float | None] = field(default_factory=dict)  # executor -> position
    specials: dict[int, float | None] = field(default_factory=dict)  # special executor -> position
    command: str = ""  # what waits on the command line: its first word, '?' for other text, '' when empty
    # executor -> path of the executor really on that fader / X key, where it is not the current page's (Fix)
    fixed: dict[int, list[int]] = field(default_factory=dict)
    encoder_bar: dict | None = None  # grandMA3's encoder bar (None: an older plugin that does not report it)

    def executor_path(self, executor: int) -> list[int]:
        """Where executor `executor`'s fader or X key really is: its fixed executor, or the current page's."""
        return self.fixed.get(executor) or ([*self.page, executor - 100] if self.page else [])


def parse_report(text: str) -> Report | None:
    """'s;v=0.0.1;pg=14.14.1.13.1;se=14.19.1.7.1;f=552,-,...;m=1:1000,2:0,5:1000;c=Store' -> Report"""
    if not text or not text.startswith("s;"):
        return None
    kv = dict(p.split("=", 1) for p in text[2:].split(";") if "=" in p)

    def path(s: str) -> list[int]:
        return [int(x) for x in s.split(".") if x.isdigit() and int(x) > 0] if s else []

    def permille(s: str | None) -> float | None:
        return None if s in (None, "", "-") else max(0.0, min(1.0, int(s) / 1000))

    r = Report(version=kv.get("v", ""), page=path(kv.get("pg", "")), specials_path=path(kv.get("se", "")),
               command=kv.get("c", ""))
    for i, v in enumerate(kv.get("f", "").split(",") if kv.get("f") else []):
        r.faders[201 + i] = permille(v)
    for item in kv.get("m", "").split(",") if kv.get("m") else []:
        n, _, v = item.partition(":")
        if n.isdigit():
            r.specials[int(n)] = permille(v)
    for item in kv.get("fx", "").split(",") if kv.get("fx") else []:
        n, _, p = item.partition(">")
        if n.isdigit() and path(p):
            r.fixed[int(n)] = path(p)
    if "fg" in kv:
        groups = []
        for item in kv["fg"].split("/") if kv["fg"] else []:
            n, _, name = item.partition(":")
            if n.isdigit():
                groups.append({"no": int(n), "name": name.strip()})
        encoders = []
        for item in kv.get("en", "").split("/") if kv.get("en") else []:
            name, _, value = item.partition(":")
            encoders.append({"attribute": name.strip(), "value": value.strip()})
        lg = int(kv["lg"]) if kv.get("lg", "").isdigit() else 0
        page, _, pages = kv.get("ep", "").partition("/")
        r.encoder_bar = {"groups": groups, "group": int(kv["fa"]) if kv.get("fa", "").isdigit() else 0,
                         "feature": kv.get("ft", "").strip(), "layerGroup": LAYER_GROUPS[min(lg, 2)],
                         "layer": kv.get("ly", "").strip(), "encoders": encoders,
                         # the feature group's encoder bank: its pages ("Gobo 1 of 2") and the one shown
                         "bank": int(kv["eb"]) if kv.get("eb", "").isdigit() else 0,
                         "page": int(page) if page.isdigit() else 0, "pages": int(pages) if pages.isdigit() else 0}
    return r


# grandMA3's encoder bar: its layer groups (ProgrammingLayerGroup 0, 1, 2) with their labels and layers, as it shows them
LAYER_GROUPS = ("values", "phaser", "steps")
LAYER_GROUP_LABELS = {"values": "Values and Timings", "phaser": "Phaser Overall", "steps": "Phaser Steps"}
LAYERS = {"values": ("Absolute", "Relative", "Fade", "Delay"),
          "phaser": ("Speed", "SpeedMaster", "Phase", "Measure", "NShot"),
          "steps": ("Accel", "Decel", "Transition", "Width")}


class FaderWriter:
    """Fader positions (and the odd command) for the plugin. Only the newest value per fader is kept and
    written every `interval` seconds as inbox lines; the plugin reads the inbox every 30 ms. While the
    inbox is empty a `ping` goes in every second: the plugin reports only while the app is running."""

    def __init__(self, inbox: Path | None = None, interval: float = 0.02, ping_every: float = 1.0):
        self.inbox = inbox or library_dir() / "OpenMidiEncoders" / "inbox.txt"
        self.interval = interval
        self.ping_every = ping_every
        self.pending: dict[str, float] = {}
        self.commands: list[str] = []
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="fader-writer", daemon=True)
        self.thread.start()

    def set(self, key: str, percent: float):
        """key: 'f 201' (executor) or 'sf 1' (special executor)"""
        with self.lock:
            self.pending[key] = percent

    def command(self, line: str):
        """A one-off plugin command, e.g. 'lock' (written with the next flush)."""
        with self.lock:
            self.commands.append(line)

    def flush(self):
        with self.lock:
            commands, values = self.commands, self.pending
            self.commands, self.pending = [], {}
        lines = commands + [f"{k} {v:.2f}" for k, v in values.items()]
        if not lines:
            return
        try:
            self.inbox.parent.mkdir(parents=True, exist_ok=True)
            with open(self.inbox, "a", encoding="ascii") as f:
                f.write("\n".join(lines) + "\n")
        except OSError:
            with self.lock:  # the plugin was renaming it: keep everything for the next try (newer values win)
                self.commands = commands + self.commands
                for k, v in values.items():
                    self.pending.setdefault(k, v)

    def ping(self):
        """Tells the plugin the app runs. Only into an empty inbox: one the plugin has not taken (it is not
        running) gets nothing more than the one ping already in it."""
        if not self.inbox.exists():
            self.command("ping")

    def _run(self):
        next_ping = 0.0
        while not self.stop.wait(self.interval):
            if time.monotonic() >= next_ping:
                next_ping = time.monotonic() + self.ping_every
                self.ping()
            self.flush()

    def close(self):
        self.stop.set()
        self.flush()


class ReportReader:
    """The plugin's report: report.txt holds one line, ending in a newline, that the plugin rewrites every
    30 ms when something changed and at least once a second (a count in it makes each one new). Each new
    complete line goes to `on_line`; what is there when the app starts is from before and is skipped."""

    def __init__(self, on_line, path: Path | None = None, interval: float = 0.015):
        self.path = path or library_dir() / "OpenMidiEncoders" / "report.txt"
        self.on_line = on_line
        self.interval = interval
        self.last = self._read()
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, name="plugin-report", daemon=True)

    def start(self):
        self.thread.start()

    def _read(self) -> str:
        try:
            with open(self.path, "rb") as f:
                return f.read(4096).decode("ascii", "replace")
        except OSError:
            return ""

    def poll(self) -> bool:
        """Hands on the report if there is a new complete one (not one the plugin is writing right now)."""
        text = self._read()
        if text == self.last or not text.endswith("\n"):
            return False
        self.last = text
        try:
            self.on_line(text.strip())
        except Exception:
            pass
        return True

    def _run(self):
        while not self.stop.wait(self.interval):
            self.poll()

    def close(self):
        self.stop.set()
