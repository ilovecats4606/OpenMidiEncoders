import pytest

from openmidiencoders.engine import ECHO_WINDOW, KEY_PRESS, KEY_RELEASE, KEY_RELEASE_USED

STORE = 66


def test_a_key_held_by_two_sources_is_pressed_once(engine):
    engine.press("midi", "key:STORE")
    engine.press("api:1", "key:STORE")
    engine.release("midi", "key:STORE")
    assert engine.injector.posted == [["k", STORE, KEY_PRESS]]
    engine.release("api:1", "key:STORE")
    assert engine.injector.posted[-1] == ["k", STORE, KEY_RELEASE]


def test_repeated_press_and_stray_release_are_ignored(engine):
    engine.release("midi", "key:STORE")
    engine.press("midi", "key:STORE")
    engine.press("midi", "key:STORE")
    assert engine.injector.posted == [["k", STORE, KEY_PRESS]]


def test_release_source_lets_go_of_everything(engine):
    engine.press("api:1", "key:STORE")
    engine.press("api:1", "key:GO")
    engine.release_source("api:1")
    assert engine.held() == {}
    assert [e[2] for e in engine.injector.posted] == [KEY_PRESS, KEY_PRESS, KEY_RELEASE, KEY_RELEASE]


def test_dual_encoder_turn_and_pressed_turn(engine):
    engine.turn("api:1", "encoder:1:inner", 3)
    engine.turn("api:1", "encoder:2:outer", -1)
    assert engine.injector.posted == [["t", 5, 3, 24, False], ["t", 8, -1, 24, False]]


def test_turning_while_the_key_is_held_marks_the_key_used(engine):
    # MA's press-and-turn: the turn is a "pressed" turn, and the release says the key was used (no calculator)
    engine.press("api:1", "encoder:1:key")
    engine.turn("api:1", "encoder:1:inner", 2)
    engine.release("api:1", "encoder:1:key")
    assert engine.injector.posted == [["k", 89, KEY_PRESS], ["t", 5, 2, 24, True], ["k", 89, KEY_RELEASE_USED]]


def test_a_tap_is_a_plain_release(engine):
    engine.press("api:1", "encoder:1:key")
    engine.release("api:1", "encoder:1:key")
    assert engine.injector.posted[-1] == ["k", 89, KEY_RELEASE]


def test_wheel_and_knobs(engine):
    engine.turn("midi", "wheel", -4)
    engine.turn("midi", "knob:301", 1)
    engine.turn("midi", "knob:special:5", 2)
    assert engine.injector.posted == [["t", 0, -4, 256, False], ["t", 16, 1, 24, False, 301, 0],
                                      ["t", 16, 2, 24, False, 0, 5]]


def test_zero_clicks_post_nothing(engine):
    engine.turn("midi", "wheel", 0)
    assert engine.injector.posted == []


def test_wrong_input_for_an_action(engine):
    with pytest.raises(ValueError):
        engine.turn("midi", "key:STORE", 1)
    with pytest.raises(ValueError):
        engine.press("midi", "fader:201")
    with pytest.raises(ValueError):
        engine.set("midi", "wheel", 0.5)


def test_faders_go_to_the_plugin(engine):
    engine.set("midi", "fader:201", 0.5)
    engine.set("midi", "fader:special:2", 1.7)  # clamped
    assert engine.faders.values == [("f 201", 50.0), ("sf 2", 100.0)]


def test_a_touched_fader_shows_the_touch_frame(engine):
    # bit = executor - 101; special executors (master faders) from 390
    engine.touch("api:1", "fader:201", True)
    engine.touch("api:1", "fader:special:1", True)
    engine.touch("api:1", "fader:201", False)
    engine.touch("api:1", "fader:special:1", False)
    assert engine.injector.posted == [["f", 100, 1], ["f", 390, 1], ["f", 100, 0], ["f", 390, 0]]
    assert engine.faders.values == []  # only the frame: the fader moves with set()


def test_the_touch_frame_stays_while_any_source_touches(engine):
    engine.touch("api:1", "fader:205", True)
    engine.touch("api:2", "fader:205", True)
    engine.touch("api:1", "fader:205", True)  # repeated
    engine.touch("api:1", "fader:205", False)
    assert engine.injector.posted == [["f", 104, 1]]
    engine.touch("api:2", "fader:205", False)
    engine.touch("api:2", "fader:205", False)  # stray
    assert engine.injector.posted == [["f", 104, 1], ["f", 104, 0]]


def test_release_source_lets_go_of_touched_faders(engine):
    engine.touch("api:1", "fader:210", True)
    engine.release_source("api:1")
    assert engine.injector.posted == [["f", 109, 1], ["f", 109, 0]]


def test_only_faders_can_be_touched_and_a_missing_frame_is_no_error(engine):
    with pytest.raises(ValueError):
        engine.touch("api:1", "knob:301", True)
    engine.injector.status.ready = False
    assert engine.touch("api:1", "fader:201", True) is False
    assert not [e for e in engine.events if e[0] == "error"]


def test_not_connected_is_reported(engine):
    engine.injector.status.ready = False
    assert engine.press("midi", "key:STORE") is False
    assert engine.events[-1][0] == "error"


REPORT = "s;v=0.0.1;pg=14.14.1.13.1;se=14.19.1.7.1;f=552,-,0,1000,,,,,,;m=1:1000,2:0,5:1000"


def test_plugin_report_gives_fader_positions(engine, clock):
    assert not engine.plugin_running
    engine.plugin_line(REPORT)
    assert engine.plugin_running
    faders = dict(engine.events)["faders"]
    assert faders == {"fader:201": 0.552, "fader:202": None, "fader:203": 0.0, "fader:204": 1.0,
                      **{f"fader:{e}": None for e in range(205, 211)},  # no executor: None (the fader is at 0)
                      "fader:special:1": 1.0, "fader:special:2": 0.0}
    engine.events.clear()
    engine.plugin_line(REPORT)  # unchanged: nothing new
    assert engine.events == []
    clock.t += 5
    assert not engine.plugin_running


def test_echo_is_only_held_back_from_the_source_that_moved_the_fader(engine, clock):
    engine.set("api:1", "fader:201", 0.3)
    assert engine.is_echo("fader:201", "api:1")
    assert not engine.is_echo("fader:201", "api:2")
    clock.t += ECHO_WINDOW
    assert not engine.is_echo("fader:201", "api:1")


def test_colours(engine):
    engine.plugin_line(REPORT)
    engine.injector.color_result = [0x26aec0, 0, -1, *([None] * 7), 0xff0000, None, 0x533e00, *([0] * 15)]
    engine.injector.leds = [0x00ff00, 0, 0, 0, 0, 0, 0, 0, 0, 0x0000ff]
    assert engine.poll_colors()
    assert engine.injector.color_items[0] == {"path": [14, 14, 1, 13, 1, 101], "kind": "exec"}
    assert engine.injector.color_items[11] == {"path": [14, 19, 1, 7, 1, 2], "kind": "special"}
    assert engine.injector.color_items[12] == {"path": [14, 14, 1, 13, 1, 191], "kind": "exec"}  # X1 = 291
    assert engine.injector.color_items[-1] == {"path": [14, 14, 1, 13, 1, 98], "kind": "exec"}  # X16 = 198
    colors = dict(engine.events)["colors"]
    assert colors["faders"]["fader:201"] == "#26aec0"
    assert colors["faders"]["fader:202"] is None
    assert colors["faders"]["fader:203"] == "unknown"
    assert colors["faders"]["fader:special:1"] == "#ff0000"
    assert colors["encoders"]["1"] == {"inner": "#00ff00", "outer": None}
    assert colors["encoders"]["5"] == {"inner": None, "outer": "#0000ff"}
    assert colors["keys"]["X1"] == "#533e00" and colors["keys"]["X16"] is None


def test_an_x_key_is_its_executors_key(engine):
    engine.plugin_line(REPORT)
    engine.press("api:1", "key:X1")
    engine.release("api:1", "key:X1")
    engine.press("api:1", "key:X16")
    assert engine.faders.commands == ["press 291", "unpress 291", "press 198"] and engine.injector.posted == []


def test_with_a_command_waiting_an_x_key_completes_it(engine):
    engine.plugin_line(REPORT + ";c=Store")
    engine.press("api:1", "key:X1")
    engine.release("api:1", "key:X1")
    keys = [e[1] for e in engine.injector.posted if e[2] == 1]
    assert keys == [144, 69, 76, 68, 84] and engine.faders.commands == []  # Executor 2 9 1 Please


def test_executor_keys_work_like_x_keys(engine):
    engine.plugin_line(REPORT)
    engine.press("api:1", "execkey:201")
    engine.release("api:1", "execkey:201")
    assert engine.faders.commands == ["press 201", "unpress 201"]
    engine.press("api:1", "key:MA1")
    engine.press("api:1", "execkey:101")  # MA held: still the executor's key (an executor key has no MA function)
    assert engine.faders.commands[-1] == "press 101"
    engine.plugin_line(REPORT + ";c=Edit")
    engine.press("api:1", "execkey:405")
    assert [e[1] for e in engine.injector.posted if e[2] == 1][-5:] == [144, 71, 67, 72, 84]  # Executor 4 0 5 Please


def test_executor_keys_are_executor_buttons(engine):
    # with the agent's executor buttons, grandMA3's own key step decides (no plugin, no command line guessing)
    engine.injector.status.exec_keys = True
    engine.plugin_line(REPORT + ";c=Copy")
    engine.press("api:1", "execkey:201")
    engine.release("api:1", "execkey:201")
    engine.press("api:1", "key:X1")
    engine.release("api:1", "key:X1")
    engine.press("api:1", "key:X9")
    assert engine.injector.posted == [["x", 35, 1, 201], ["x", 35, 0, 201], ["x", 19, 1, 291], ["x", 19, 0, 291],
                                      ["x", 27, 1, 191]]
    assert engine.faders.commands == []


def test_executor_buttons_need_no_plugin_and_ma_x_is_still_the_key(engine):
    engine.injector.status.exec_keys = True
    assert engine.press("api:1", "execkey:101") is True  # no plugin report at all
    engine.press("api:1", "key:MA1")
    engine.press("api:1", "key:X1")
    engine.release("api:1", "key:MA1")
    engine.release("api:1", "key:X1")  # released the way it was pressed
    assert engine.injector.posted == [["x", 35, 1, 101], ["k", MA, 1], ["k", 19, 1], ["k", MA, 0], ["k", 19, 0]]


def test_an_executor_button_held_from_two_sources_is_pressed_once(engine):
    engine.injector.status.exec_keys = True
    engine.press("midi", "execkey:201")
    engine.press("api:1", "execkey:201")
    engine.release("midi", "execkey:201")
    assert engine.injector.posted == [["x", 35, 1, 201]]
    engine.release_source("api:1")
    assert engine.injector.posted[-1] == ["x", 35, 0, 201] and engine.held() == {}


def test_with_ma_held_an_x_key_is_the_key_itself(engine):
    engine.plugin_line(REPORT)
    engine.press("api:1", "key:MA1")
    engine.press("api:1", "key:X1")
    engine.release("api:1", "key:MA1")
    engine.release("api:1", "key:X1")  # released as it was pressed
    assert engine.injector.posted == [["k", MA, 1], ["k", 19, 1], ["k", MA, 0], ["k", 19, 0]]
    assert engine.faders.commands == []


def test_x_keys_without_the_plugin_say_so(engine):
    with pytest.raises(ValueError, match="plugin"):  # an app gets it as "rejected"
        engine.press("api:1", "key:X1")
    assert "plugin" in dict(engine.events)["notice"] and engine.faders.commands == []
    with pytest.raises(ValueError):
        engine.press("api:1", "execkey:201")
    assert engine.release("api:1", "execkey:201") is True and engine.held() == {}  # nothing was left held



# ---- double press, the two MA keys, desk lock ------------------------------------------------------
MENU, PAUSE, MA = 9, 40, 2


def test_a_quick_second_menu_press_is_a_double_press(engine, clock):
    for _ in range(2):
        engine.press("api:1", "key:MENU")
        engine.release("api:1", "key:MENU")
        clock.t += 0.2
    assert engine.injector.posted == [["k", MENU, 1], ["k", MENU, 0], ["k", MENU, 3], ["k", MENU, 0]]


def test_a_slow_second_press_and_a_third_press_are_single(engine, clock):
    for dt in (0.6, 0.1, 0.1, 0.1):  # slow (single), quick (double), then the next starts over
        engine.press("api:1", "key:MENU")
        engine.release("api:1", "key:MENU")
        clock.t += dt
    assert [e[2] for e in engine.injector.posted if e[2] != 0] == [1, 1, 3, 1]


def test_only_keys_with_a_double_press_function_get_one(engine, clock):
    for _ in range(2):
        engine.press("api:1", "key:NUM1")
        engine.release("api:1", "key:NUM1")
        clock.t += 0.1
    assert [e[2] for e in engine.injector.posted] == [1, 0, 1, 0]  # "11", not a double press


def test_the_two_ma_keys_are_one_key_in_grandma3(engine):
    engine.press("api:1", "key:MA1")
    engine.press("api:1", "key:MA2")
    engine.release("api:1", "key:MA1")
    assert engine.injector.posted == [["k", MA, 1]]
    engine.release("api:1", "key:MA2")
    assert engine.injector.posted == [["k", MA, 1], ["k", MA, 0]]


def test_ma_ma_pause_toggles_the_desk_lock_through_the_plugin(engine):
    engine.plugin_line(REPORT)
    engine.press("api:1", "key:MA1")
    engine.press("midi", "key:MA2")
    engine.press("api:1", "key:PAUSE")
    engine.release("api:1", "key:PAUSE")
    assert engine.faders.commands == ["lock"]
    assert ["k", PAUSE, 1] not in engine.injector.posted and ["k", PAUSE, 0] not in engine.injector.posted


def test_one_ma_key_and_pause_is_ma_pause(engine):
    engine.press("api:1", "key:MA1")
    engine.press("api:1", "key:PAUSE")
    assert engine.injector.posted == [["k", MA, 1], ["k", PAUSE, 1]] and engine.faders.commands == []


def test_an_app_can_turn_the_desk_lock_off_for_its_presses(engine):
    engine.plugin_line(REPORT)
    engine.set_desk_lock("api:1", False)
    engine.press("api:1", "key:MA1")
    engine.press("api:1", "key:MA2")
    engine.press("api:1", "key:PAUSE")
    assert engine.faders.commands == [] and engine.injector.posted == [["k", MA, 1], ["k", PAUSE, 1]]
    engine.release("api:1", "key:PAUSE")
    engine.set_desk_lock("api:1", True)
    engine.press("api:1", "key:PAUSE")
    assert engine.faders.commands == ["lock"]


def test_desk_lock_without_the_plugin_says_so(engine):
    engine.press("api:1", "key:MA1")
    engine.press("api:1", "key:MA2")
    with pytest.raises(ValueError, match="plugin"):
        engine.press("api:1", "key:PAUSE")
    assert engine.faders.commands == [] and "plugin" in dict(engine.events)["notice"]


# ---- key backlights -------------------------------------------------------------------------------
def test_backlights_follow_grandma3s_key_state(engine):
    engine.injector.keys = {"pressed": [66], "active": [19, 128]}
    assert engine.poll_keys()
    assert dict(engine.events)["keys"] == {"HIGHLIGHT": "on", "CLEAR": "on"}
    engine.events.clear()
    assert engine.poll_keys() and engine.events == []  # unchanged
    engine.injector.status.ready = False
    engine.poll_keys()
    assert dict(engine.events)["keys"] == {}


def test_a_refused_key_is_not_left_held(engine):
    for _ in range(3):  # the plugin is not running: each press is refused, none is ignored as a repeat
        with pytest.raises(ValueError):
            engine.press("api:1", "key:X1")
        engine.release("api:1", "key:X1")
    assert engine.held() == {}


def test_spammed_keys_end_released(engine):
    import random
    rnd = random.Random(1)
    keys = ["key:STORE", "key:GO", "key:MA1", "key:MA2", "key:NUM1", "encoder:1:key"]
    for _ in range(2000):
        k, src = rnd.choice(keys), rnd.choice(["api:1", "api:2"])
        (engine.press if rnd.random() < 0.5 else engine.release)(src, k)
    for k in keys:
        for src in ("api:1", "api:2"):
            engine.release(src, k)
    assert engine.held() == {} and engine.codes_down == {}


BAR_REPORT = ("s;v=0.0.1;pg=14.14.1.13.7;se=14.19.1.7.1;f=530,-,-,-,-,-,-,-,-,-;m=1:530,2:0,5:1000;c=;"
              "fx=201>14.14.1.13.6.101,291>14.14.1.13.6.191;fg=1:Dimmer/2:Position/4:Color;fa=2;ft=PanTilt;lg=1;"
              "ly=Phase;en=P:12.5/T:;n=9")


def test_a_fixed_executor_keeps_its_led_colour_after_a_page_change(engine):
    # Fix Page 6.201, then Page 7: fader 201 still shows (and moves) page 6's executor 201
    engine.plugin_line(BAR_REPORT)
    items = dict(engine.color_items())
    assert items["fader:201"]["path"] == [14, 14, 1, 13, 6, 101]
    assert items["fader:202"]["path"] == [14, 14, 1, 13, 7, 102]  # not fixed: the current page's
    assert items["key:X1"]["path"] == [14, 14, 1, 13, 6, 191]      # X1 = executor 291, fixed too
    assert items["key:X2"]["path"] == [14, 14, 1, 13, 7, 192]


def test_the_encoder_bar_comes_from_the_plugin(engine):
    engine.plugin_line(BAR_REPORT)
    bar = engine.encoder_bar
    assert [g["name"] for g in bar["groups"]] == ["Dimmer", "Position", "Color"]
    assert [g["no"] for g in bar["groups"]] == [1, 2, 4]
    assert (bar["group"], bar["feature"], bar["layerGroup"], bar["layer"]) == (2, "PanTilt", "phaser", "Phase")
    assert bar["encoders"] == [{"attribute": "P", "value": "12.5"}, {"attribute": "T", "value": ""}]
    assert ("encoderbar", bar) in engine.events
    assert engine.snapshot()["encoderBar"] == bar
    n = len(engine.events)
    engine.plugin_line(BAR_REPORT.replace("n=9", "n=10"))  # unchanged
    assert not [e for e in engine.events[n:] if e[0] == "encoderbar"]


def test_encoder_bar_buttons_go_to_the_plugin(engine):
    engine.plugin_line(BAR_REPORT)  # the plugin runs
    engine.press("api:1", "featuregroup:4")
    engine.release("api:1", "featuregroup:4")
    engine.press("api:1", "layergroup:steps")
    engine.press("api:1", "layer:fade")
    assert engine.faders.commands == ["fg 4", "lg 2", "ly Fade"]
    assert engine.injector.posted == []  # no hardware input


def test_encoder_bar_buttons_need_the_plugin(engine):
    import pytest
    with pytest.raises(ValueError, match="plugin"):
        engine.press("api:1", "featuregroup:2")


def test_encoder_pages_cycle_like_grandma3s_page_cell(engine):
    report = BAR_REPORT.replace("n=9", "eb=3;ep=1/2;n=9")
    engine.plugin_line(report)
    assert (engine.encoder_bar["bank"], engine.encoder_bar["page"], engine.encoder_bar["pages"]) == (3, 1, 2)
    engine.press("api:1", "encoderpage:next")
    engine.press("api:1", "encoderpage:prev")
    engine.press("api:1", "encoderpage:2")
    engine.plugin_line(report.replace("ep=1/2", "ep=2/2").replace("n=9", "n=10"))
    engine.press("api:1", "encoderpage:next")  # wraps around
    assert engine.faders.commands == ["ep 3 2", "ep 3 2", "ep 3 2", "ep 3 1"]
