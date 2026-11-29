import pytest

from openmidiencoders import controls


def test_key_codes_are_grandma3s(enums):
    vk = enums["VirtualKeyCode"]
    assert enums["version"] == "2.5.1.1"
    for name, code in controls.KEY_CODES.items():
        assert code == (vk["MA2"] if name in ("MA1", "MA2") else vk[name]), name  # onPC has only MA2
    assert controls.ENCODER_INSIDE1 == vk["ENCODER_INSIDE1"] and controls.EXECUTOR_KEY == vk["EXECUTOR"]


def test_encoder_types_are_grandma3s(enums):
    et = enums["EncoderType"]
    assert (controls.WHEEL_MASTER, controls.INSIDE1, controls.EXECUTOR_ENCODER) == (
        et["WheelMaster"], et["Inside1"], et["Executor"])


@pytest.mark.parametrize("action_id, kind, code, label", [
    ("key:store", "key", 66, "Store"),
    ("key:NUM7", "key", 74, "7"),
    ("key:MA", "key", 2, "MA (1)"),
    ("key:MA2", "key", 2, "MA (2)"),
    ("encoder:3:key", "encoder_key", 93, "Encoder 3 inner key (press the knob)"),
    ("encoder:3:outerkey", "encoder_key", 94, "Encoder 3 key (round key)"),
])
def test_buttons(action_id, kind, code, label):
    a = controls.parse(action_id)
    assert (a.kind, a.code, a.label, a.input) == (kind, code, label, "button")


def test_turns_and_faders():
    a = controls.parse("encoder:2:outer")
    assert (a.encoder, a.ring, a.input) == (2, "outer", "relative")
    assert controls.parse("wheel").input == "relative"
    knob = controls.parse("knob:301")
    assert (knob.executor, knob.input) == (301, "relative")
    assert controls.parse("knob:special:5").label == "Grand knob"
    fader = controls.parse("fader:201")
    assert (fader.executor, fader.input) == (201, "absolute")
    assert controls.parse("fader:special:1").special == 1


def test_executor_keys():
    a = controls.parse("execkey:101")
    assert a.input == "button" and a.executor == 101 and a.code == 0


@pytest.mark.parametrize("bad", ["", "key:NOPE", "encoder:6:inner", "encoder:1:middle", "fader:200", "fader:500",
                                 "knob:special:99", "wheel:1", "execkey:abc", "osc:/foo"])
def test_unknown_actions(bad):
    with pytest.raises(ValueError):
        controls.parse(bad)


def test_catalogue_round_trips():
    actions = controls.catalogue()
    assert len({a.id for a in actions}) == len(actions)
    for a in actions:
        assert controls.parse(a.id) == a


def test_x_keys_are_executors_291_to_298_and_191_to_198():
    from openmidiencoders.controls import X_KEY_EXECUTORS, parse
    assert [X_KEY_EXECUTORS[f"X{n}"] for n in (1, 8, 9, 16)] == [291, 298, 191, 198]
    assert parse("key:X3").executor == 293 and parse("key:STORE").executor == 0
