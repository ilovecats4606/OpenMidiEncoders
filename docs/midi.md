# MIDI mappings

A **mapping** (a *binding* in the code, `midi/mapping.py`) links one MIDI control to one OpenMidiEncoders
[action](actions.md). MIDI comes in through [mido](https://mido.readthedocs.io) with the python-rtmidi backend
(Windows MultiMedia MIDI, macOS CoreMIDI). OpenMidiEncoders sends no MIDI.

## Ports

* The MIDI page lists every MIDI **input** port (`mido.get_input_names()`); tick the ones to listen to. The chosen
  names are saved (`midi_inputs`).
* Every 2 seconds the list is read again: a chosen port that disappeared (unplugged) is closed, one that came
  back is opened. When a port closes, every key the MIDI source held is released in grandMA3
  (`Engine.release_source("midi")`).
* **Re-plugged devices on Windows.** Windows names ports with a number (`nanoKONTROL2 1`) that can change when
  the device is plugged into another USB port. A saved name matches a present port of the same name, or else
  a port whose name without the trailing number is the same (`port_base`). macOS does not number ports.
* A port that cannot be opened (used by another program) shows the error on the MIDI page and is tried again on
  the next refresh.
* **macOS.** Ports come from CoreMIDI: hardware controllers, the IAC Driver buses (enable them in *Audio MIDI
  Setup*) and virtual ports other apps create. CoreMIDI keeps its port list current only for the thread that made
  the first MIDI call, so OpenMidiEncoders does every port call (list, open, close) on one MIDI thread; ports that
  appear or come back while it runs are found within 2 seconds.

All MIDI input is one source, `midi`, for the [engine](behaviour.md): a key held on two MIDI controllers counts
once.

## A mapping

| Field | Values | Meaning |
|---|---|---|
| grandMA3 (`action`) | an action id | what it does (`key:STORE`, `encoder:1:inner`, `fader:201`, …) |
| Message | Note, Control change (CC), Pitch bend | which kind of MIDI message |
| Number | 0–127 | the note or controller number (not used for pitch bend) |
| Channel | 1–16, or Any (0) | the MIDI channel |
| Reads as (`mode`) | see below | how the message's value becomes input |
| Speed (`scale`) | 0.1 – 16 (steps of 0.5) | relative actions only: detents per step |
| Controller (`port`) | a port, or Any controller | only messages from this port (matched by name, see above) |
| On (`enabled`) | on / off | a switched-off mapping does nothing |

A message is used by **every** enabled mapping it matches (port, channel, message type and number). Mapping one
control twice is allowed (the learn dialog warns: *Both will run*), e.g. to press two keys at once.

## Reads as

Which modes are offered depends on what the action takes: press/release (keys), turns (encoders, wheel, knobs) or
a position (faders).

| Mode | Label | For | Value → input |
|---|---|---|---|
| `note` | Note on / off | keys | note on with velocity > 0 presses; note off, or note on with velocity 0, releases |
| `cc_button` | CC on / off | keys | value > 0 presses, 0 releases |
| `twos` | Relative: 1 up, 127 down | turns | two's complement: 1…63 = +1…+63, 127…65 = −1…−63 (64 = −64) |
| `offset` | Relative: 65 up, 63 down | turns | value − 64 (64 = no change) |
| `sign` | Relative: 1 up, 65 down | turns | sign bit: 1…63 = +1…+63, 65…127 = −1…−63 |
| `knob` | Knob 0–127, turns by the change | turns | an absolute knob used as an encoder: the difference to the previous value (the first message after start only sets the reference) |
| `step_up` | One step up per message | turns | each press (value > 0) is +1; releases are ignored |
| `step_down` | One step down per message | turns | each press is −1 |
| `absolute` | Position 0–127 | faders | value / 127 (pitch bend: (pitch + 8192) / 16383) |

### Speed

For turn modes, the number of steps is multiplied by **Speed** before it goes to grandMA3 as detents.
Fractions are kept per mapping and added to the next message (speed 0.5: two steps = one detent; speed 2: one
step = two detents). grandMA3 itself decides what a detent does (its console step sizes: dual encoders and knobs
24 detents per turn, the level wheel 256).

## Learning

*Add mapping* → choose the action → **Learn MIDI**. The first message heard fills in the fields with a guess
(`guess()`):

| First message | Action takes | Guess |
|---|---|---|
| Pitch bend | a position | Pitch bend, Position |
| Pitch bend | turns | Pitch bend, Knob |
| Note | press/release | Note, Note on / off |
| Note | turns | Note, One step up per message |
| Note | a position | Note, Position (velocity) |
| CC | press/release | CC, CC on / off |
| CC | a position | CC, Position |
| CC with value 1–15 or 113–127 | turns | CC, Relative 1 up / 127 down (a small step either way: a relative encoder) |
| CC with value 49–79 | turns | CC, Relative 65 up / 63 down |
| CC with another value | turns | CC, Knob |

The channel and the port of the message are taken over; change *Controller* to *Any controller* to use the
mapping with every controller. The release of a button that was just learned (note off / value 0 of the same
control) is ignored, so it does not replace the learned message. While the learn dialog is open, MIDI goes only to
the dialog.

## Monitor

The MIDI page's monitor shows each message (`Note 36 · ch 10 · velocity 100`, `CC 16 · ch 1 · value 1`,
`Pitch bend · ch 1 · 8192`), the mappings that used it and the port. It shows only messages from ticked ports, and
only note on/off, control change and pitch bend (other MIDI messages are ignored everywhere).

## Examples

| Controller | Mapping |
|---|---|
| A button sending note 36 | `key:PLEASE`, Note 36, Note on / off |
| An endless encoder sending CC 16 with 1 / 127 | `encoder:1:inner`, CC 16, Relative 1 up / 127 down, speed 1 |
| An endless encoder sending CC 16 with 65 / 63 | `wheel`, CC 16, Relative 65 up / 63 down, speed 4 |
| A pot sending CC 21 0–127 | `knob:301`, CC 21, Knob 0–127 |
| A slider sending CC 0 0–127 | `fader:201`, CC 0, Position 0–127 |
| A motor fader sending pitch bend | `fader:special:1`, Pitch bend, Position |
