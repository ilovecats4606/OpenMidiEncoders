from openmidiencoders.keylights import LED_TOKENS, ON, backlights


def test_keys_light_while_grandma3_sets_their_led_token():
    assert backlights(set(), {19, 21, 51, 56, 134, 135, 210}) == {
        "HIGHLIGHT": ON, "SOLO": ON, "ALIGN": ON, "HELP": ON, "FREEZE": ON, "BLIND": ON, "PREVIEW": ON}
    assert backlights(set(), {128, 277}) == {"CLEAR": ON, "FIXTURE": ON}  # something to clear; Fixture is default


def test_keys_that_share_a_token_light_together():
    assert backlights(set(), {3}) == {"GO": ON, "DEF_GO": ON}


def test_flashing_is_grandma3_switching_the_bit():
    assert backlights(set(), {84}) == {"UPDATE": ON}
    assert backlights(set(), set()) == {}
    assert backlights(set(), {90}) == {"EDIT": ON} and backlights(set(), {47}) == {"ESC": ON}  # edit recipe


def test_held_keys_do_not_light_except_the_ma_keys():
    assert backlights({42, 66, 89, 94}, set()) == {}
    assert backlights({2}, set(), held={"MA2"}) == {"MA2": ON}
    assert backlights({2}, set()) == {"MA1": ON, "MA2": ON}  # held by grandMA3's keyboard: both


def test_every_key_with_a_led_token_exists():
    from openmidiencoders import controls
    assert set(LED_TOKENS) <= set(controls.KEY_CODES)
