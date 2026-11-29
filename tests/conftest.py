import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture
def enums():
    """grandMA3 2.5.1.1's Enums, dumped from MA with dev/enums.lua."""
    return json.loads((ROOT / "tests" / "fixtures" / "ma-2.5.1.1-enums.json").read_text(encoding="utf-8"))


class FakeStatus:
    def __init__(self, ready=True):
        self.ready = ready
        self.state = "connected" if ready else "off"
        self.text = "Connected" if ready else "No grandMA3 selected"
        self.pid = 1234 if ready else 0
        self.version = "2.5.1.1" if ready else ""
        self.exec_keys = False  # the agent's executor buttons (tests that use them turn this on)


class FakeInjector:
    """Records what would be posted to grandMA3."""

    def __init__(self, ready=True):
        self.status = FakeStatus(ready)
        self.posted = []
        self.color_result = None
        self.leds = None
        self.keys = None  # what key_states() returns

    def post(self, events):
        if not self.status.ready:
            return self.status.text
        self.posted.extend(events)
        return "ok"

    def colors(self, items):
        self.color_items = items
        return self.color_result

    def encoder_leds(self):
        return self.leds

    def key_states(self):
        return self.keys


class FakeFaders:
    def __init__(self):
        self.values = []
        self.commands = []

    def set(self, key, percent):
        self.values.append((key, percent))

    def command(self, line):
        self.commands.append(line)


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def engine(clock):
    from openmidiencoders.engine import Engine

    e = Engine(FakeInjector(), FakeFaders(), clock=clock)
    e.events = []
    e.subscribe(lambda ev, payload: e.events.append((ev, payload)))
    return e
