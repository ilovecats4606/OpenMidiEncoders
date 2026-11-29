"""Key backlights, exactly as grandMA3 sets them.

grandMA3 keeps the state of the key LEDs in its key handler (the agent reads it: keyStates): one bit per
LED token. Each key shows one token (virtual_keys.xml: its LedToken, else the keyword the key gives
without a modifier), and grandMA3 itself switches the bits on and off - also to flash a key: Update when
there is something to update, At with a filter active, Edit and Esc in edit recipe mode. A key is lit
while its token's bit is set. The MA keys are the exception: they light while held (UseKeyStatusForLED).
"""
from __future__ import annotations

from . import controls

ON = "on"

# key -> its LED token (index in grandMA3 2.5.1.1's token list, GetTokenNameByIndex)
LED_TOKENS = {
    "PREV": 152, "NEXT": 151, "SET": 160, "UP": 158, "SELFIX": 124, "DOWN": 159, "MENU": 323,
    "HIGHLIGHT": 19, "SOLO": 21, "FREEZE": 134, "PREVIEW": 210, "BLIND": 135, "XKEYS": 105, "LIST": 211,
    "DEF_GO": 3, "DEF_PAUSE": 18, "DEF_GOBACK": 4, "GO": 3, "PAUSE": 18, "GOBACK": 4, "GOFAST": 5,
    "GOBACKFAST": 6, "LEARN": 9, "ON": 7, "OFF": 8, "MOVE": 88, "COPY": 86, "DELETE": 93, "ALIGN": 51,
    "STOMP": 49, "HELP": 56, "SELECT": 24, "GOTO": 16, "FIXTURE": 277, "GROUP": 301, "SEQUENCE": 302,
    "CUE": 305, "PRESET": 300, "EDIT": 90, "ASSIGN": 95, "UPDATE": 84, "STORE": 83, "PLUS": 141,
    "MINUS": 142, "THRU": 148, "DOT": 149, "AT": 48, "SLASH": 150, "FULL": 268, "CLEAR": 128, "ESC": 47,
    "USER1": 103, "USER2": 104,
}

MA_CODE = controls.KEY_CODES["MA2"]  # the only MA key grandMA3 onPC has


def backlights(pressed: set[int], active: set[int], held=()) -> dict[str, str]:
    """grandMA3's key state -> {key name: "on"}; keys not listed are dark.
    pressed: key codes grandMA3 has down; active: its LED token bits; held: key names OpenMidiEncoders
    itself holds (tells the two MA keys apart)."""
    lit = {key: ON for key, token in LED_TOKENS.items() if token in active}
    if MA_CODE in pressed:
        mine = [k for k in ("MA1", "MA2") if k in held]
        for k in mine or ("MA1", "MA2"):  # held elsewhere (grandMA3's own keyboard): both
            lit[k] = ON
    return lit
