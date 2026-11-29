import mido
import pytest

from openmidiencoders.midi import ports
from openmidiencoders.midi.mapping import Binding, Router, guess, same_port


class Recorder:
    def __init__(self):
        self.calls = []

    def press(self, src, action):
        self.calls.append(("press", action))

    def release(self, src, action):
        self.calls.append(("release", action))

    def turn(self, src, action, clicks):
        self.calls.append(("turn", action, clicks))

    def set(self, src, action, value):
        self.calls.append(("set", action, round(value, 3)))


def note(n, vel=127, ch=0):
    return mido.Message("note_on", note=n, velocity=vel, channel=ch)


def cc(n, v, ch=0):
    return mido.Message("control_change", control=n, value=v, channel=ch)


def route(binding, *messages, port="pad 1"):
    rec = Recorder()
    router = Router(rec, [binding])
    for m in messages:
        router.handle(port, m)
    return rec.calls


def test_note_presses_and_releases():
    b = Binding("key:STORE", "note", 36)
    assert route(b, note(36), note(36, 0), mido.Message("note_off", note=36)) == [
        ("press", "key:STORE"), ("release", "key:STORE"), ("release", "key:STORE")]


def test_cc_button():
    assert route(Binding("key:GO", "cc", 20, mode="cc_button"), cc(20, 127), cc(20, 0)) == [
        ("press", "key:GO"), ("release", "key:GO")]


@pytest.mark.parametrize("mode, values, clicks", [
    ("twos", [1, 3, 127, 125], [1, 3, -1, -3]),
    ("offset", [65, 63, 70], [1, -1, 6]),
    ("sign", [1, 65, 67], [1, -1, -3]),
    ("knob", [10, 12, 9], [2, -3]),  # the first message only sets the start
    ("step_up", [127, 0, 127], [1, 1]),
    ("step_down", [127], [-1]),
])
def test_relative_modes(mode, values, clicks):
    calls = route(Binding("encoder:1:inner", "cc", 16, mode=mode), *[cc(16, v) for v in values])
    assert [c[2] for c in calls] == clicks


def test_speed_keeps_the_remainder():
    calls = route(Binding("wheel", "cc", 16, mode="twos", scale=0.5), *[cc(16, 1)] * 4)
    assert calls == [("turn", "wheel", 1), ("turn", "wheel", 1)]


def test_absolute_and_pitch_bend():
    assert route(Binding("fader:201", "cc", 0, mode="absolute"), cc(0, 127), cc(0, 0)) == [
        ("set", "fader:201", 1.0), ("set", "fader:201", 0.0)]
    pb = Binding("fader:201", "pitchbend", mode="absolute")
    assert route(pb, mido.Message("pitchwheel", pitch=8191)) == [("set", "fader:201", 1.0)]


def test_channel_port_and_enabled_filters():
    b = Binding("key:STORE", "note", 36, channel=2, port="pad 1")
    assert route(b, note(36, ch=0)) == []
    assert route(b, note(36, ch=1)) == [("press", "key:STORE")]
    assert route(b, note(36, ch=1), port="other 1") == []
    assert route(b, note(36, ch=1), port="pad 3") == [("press", "key:STORE")]  # same device, new number
    b.enabled = False
    assert route(b, note(36, ch=1)) == []


def test_refused_actions_do_not_break_routing():
    class Refuses(Recorder):
        def press(self, src, action):
            raise ValueError("refused")

    rec = Refuses()
    seen = []
    router = Router(rec, [Binding("execkey:101", "note", 1)])
    router.on_message = lambda port, msg, used: seen.append(len(used))
    router.handle("p", note(1))
    assert seen == [1]


def test_learning_takes_every_message_until_stopped():
    rec = Recorder()
    router = Router(rec, [Binding("key:STORE", "note", 36)])
    heard = []
    router.learning = lambda port, msg: heard.append(msg.type)
    router.handle("p", note(36))
    router.handle("p", cc(1, 5))
    assert heard == ["note_on", "control_change"] and rec.calls == []
    router.learning = None
    router.handle("p", note(36))
    assert rec.calls == [("press", "key:STORE")]


def test_other_messages_are_ignored():
    assert route(Binding("key:STORE", "note", 36), mido.Message("clock"), mido.Message("program_change")) == []


@pytest.mark.parametrize("action, msg, message, number, mode", [
    ("key:STORE", note(36), "note", 36, "note"),
    ("key:STORE", cc(5, 127), "cc", 5, "cc_button"),
    ("encoder:1:inner", cc(16, 1), "cc", 16, "twos"),
    ("encoder:1:inner", cc(16, 127), "cc", 16, "twos"),
    ("encoder:1:inner", cc(16, 65), "cc", 16, "offset"),
    ("encoder:1:inner", cc(16, 40), "cc", 16, "knob"),
    ("encoder:1:inner", note(40), "note", 40, "step_up"),
    ("fader:201", cc(7, 99), "cc", 7, "absolute"),
    ("fader:201", mido.Message("pitchwheel", pitch=0), "pitchbend", 0, "absolute"),
])
def test_guess(action, msg, message, number, mode):
    b = guess(action, "pad 1", msg)
    assert (b.action, b.message, b.number, b.mode, b.channel, b.port) == (action, message, number, mode, 1, "pad 1")


def test_binding_round_trip():
    b = Binding("wheel", "cc", 3, 4, "offset", "pad 1", 2.5, False)
    assert Binding.from_dict(b.to_dict()) == b
    assert Binding.from_dict({**b.to_dict(), "unknown": 1}) == b


def test_same_port():
    assert same_port("nanoKONTROL2 1", "nanoKONTROL2 3")
    assert not same_port("Port A", "Port B")
    assert same_port("loopMIDI", "loopMIDI")


def test_inputs_follow_unplug_and_replug(monkeypatch):
    present = ["pad 1"]
    opened, closed = [], []

    class Port:
        def __init__(self, name):
            self.name = name

        def close(self):
            closed.append(self.name)

    monkeypatch.setattr(mido, "open_input", lambda name, callback: opened.append(name) or Port(name))
    inputs = ports.Inputs(on_message=lambda p, m: None, on_closed=closed.append, list_ports=lambda: list(present))
    inputs.set_ports(["pad 1"])
    assert opened == ["pad 1"] and inputs.is_open("pad 1")
    present.clear()
    inputs.refresh()
    assert not inputs.open_ports and inputs.errors["pad 1"] == "not connected"
    present.append("pad 2")  # plugged in again, Windows gave it a new number
    inputs.refresh()
    assert opened == ["pad 1", "pad 2"] and "pad 1" not in inputs.errors
    inputs.close()
    assert not inputs.open_ports


def test_macos_port_calls_all_run_on_one_midi_thread(monkeypatch):
    # CoreMIDI keeps its port list current only for the thread of the first MIDI call
    import threading

    from openmidiencoders.midi import ports
    monkeypatch.setattr(ports.sys, "platform", "darwin")
    monkeypatch.setattr(ports, "_calls", None)
    names = []
    worker = threading.Thread(target=lambda: names.append(ports.midi_call(lambda: threading.current_thread().name)))
    worker.start()
    worker.join()
    names.append(ports.midi_call(lambda: threading.current_thread().name))
    assert names == ["midi-ports", "midi-ports"]
    try:
        ports.midi_call(lambda: 1 / 0)
    except ZeroDivisionError:
        pass
    else:
        raise AssertionError("the error of the call must reach the caller")
