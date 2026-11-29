# How keys, encoders and faders behave

OpenMidiEncoders' engine (`engine.py`) sends input the way a console's drivers do, so grandMA3 cannot tell it
from console hardware. This page describes every rule it applies.

## Sources

Every input comes from a **source**: `midi` (all MIDI controllers together), `api:<n>` (one per connected app),
or the GUI. Sources matter for held keys, touches and the desk lock switch.

## Keys held from several sources

* A key (action) held by two sources is pressed in grandMA3 once and released when the last source lets go.
* Two actions with the same key code count once as well: grandMA3 onPC has a single MA key, and both `key:MA1`
  and `key:MA2` press it; it is released when neither is held (`codes_down` counts per key code).
* A repeated press from a source that already holds the key is ignored; so is a release from a source that does
  not hold it.
* When a source goes away (an app disconnects, a MIDI port closes), everything it held is released and every
  fader it touched is let go.
* A press that is refused (e.g. needs the plugin) does not count as held, so the next press is a press again.

## Double presses

Menu, Prvw and Help have a *DoublePress* function in grandMA3's `virtual_keys.xml`. As a console driver does,
the engine sends their second press within **0.4 s** as a double press (key state 3) instead of a press:

| Key | Pressed twice quickly |
|---|---|
| Menu | saves the show (SaveShow) |
| Prvw | toggles Preview mode |
| Help | shows the help overlay |

## The two MA keys and the desk lock

A command wing has two MA keys; grandMA3 onPC has one. Both MA actions press grandMA3's MA key, but the engine
tells them apart:

* **MA + MA + Pause** (both MA keys held, then Pause) toggles the **desk lock**, as on a console. grandMA3 onPC
  cannot do this with its single MA key, and a command cannot unlock the desk, so the engine asks the plugin to
  press the computer keyboard's Pause key (`lock`), which toggles grandMA3's lock. The Pause press itself and its
  release do not reach grandMA3.
* An app can switch this off for its own presses (`{"type": "options", "deskLock": false}`; commandPad's setting
  *MA + MA + Pause locks the desk*): Pause is then just MA + Pause.
* Without the plugin running, MA + MA + Pause is refused with *The desk lock (MA + MA + Pause) needs the
  OpenMidiEncoders plugin in grandMA3*.
* Key backlights: the MA keys light while held. When grandMA3's own MA key is down from somewhere else (its
  keyboard shortcut), both light.

The plugin also fixes grandMA3 onPC's missing MA1 key for key functions (see [The plugin](plugin.md#the-ma-key-fix)).

## Executor keys and X keys

An executor's key on a console is an **executor button**: a key event (`EXEC`, or the X key's code) that names its
executor and first goes through grandMA3's hardware key step. That step decides what the key does:

* With nothing waiting on the command line, the executor's own key function runs (Go+, Flash, Toggle, Temp, …).
  An empty executor does nothing.
* With a command waiting, the key is the executor for that command: `Copy` 201 202 → `Copy Page 1.201 At Page
  1.202`; `Move`, `Delete`, `Store`, `Off`, `Assign Sequence 1` + key, … work the same way.
* The step remembers its decision in the button's record, so the release goes the same way as the press.

OpenMidiEncoders runs that same step through the agent ([agent](agent.md#executor-buttons)), so executor keys work
as on a console in every mode. The engine chooses per press (and the release always goes the way its press went):

| Mode | When | What is sent |
|---|---|---|
| `key` | an X key while MA or Xkeys is held (also MA held in grandMA3 itself) | the plain X key: MA + X1 = Clone, Xkeys + X1 = XKey 1 |
| `button` | the agent can do executor buttons (`execKeys` in its status; normal case) | an executor button (`['x', code, state, executor]`) |
| `exec` | no executor buttons, plugin running, nothing waiting on the command line | plugin `press <executor>` / `unpress <executor>` (`Press` / `Unpress Executor`) |
| `name` | no executor buttons, plugin running, a command waiting | `Executor`, the digits, `Please` as console keys (on the press only) |
| refused | no executor buttons and no plugin | *Executor keys and X keys need the OpenMidiEncoders plugin in grandMA3* |

The last three are a fallback for a grandMA3 build whose key step does not match the agent's profile.

## Pressed turns

Turning a dual encoder while its inner knob or its round key is held is a **pressed turn** (grandMA3's faster
press-and-turn). The engine marks the turn as pressed and remembers that the key was used; when the key is then
released, the release is sent as *released after turning* (state 4), so grandMA3 does not open its calculator.

## Faders and the touch frame

* **Position.** `set` sends the position to the plugin (only the newest value per fader is written, every 20 ms;
  see [plugin](plugin.md#inbox)). The plugin calls `SetFader` on the executor, so each executor's own fader
  function applies (Master, XFade, Temp, …). Executor faders are on the current page; special executors 1 and 2
  are the master faders.
* **Positions back.** The plugin reports executor faders 201–210 and the master faders (special executors 1, 2;
  5 is the Grand master and is reported but not passed on). Changes go to the apps as `faders`. An executor with
  nothing assigned has no level: its value is `null` (apps show the fader at 0).
* **No echo.** A position grandMA3 reports within 0.4 s after a source set that fader is not sent back to that
  source (it would fight the finger).
* **Touch frame.** `touch` with `down: true` shows grandMA3's white frame around the executor (in the Playbacks
  window; SM 1 / SM 2 for the master faders), as touching a console fader does. It stays while any source touches
  the fader and goes when the last one lets go. It is cosmetic: a frame that cannot be shown (grandMA3 not
  connected) is not an error. Disconnecting or quitting clears every frame OpenMidiEncoders set.
* Faders need the plugin. Without it a `set` still succeeds for the app, but nothing moves in grandMA3.

## LED colours

Every 150 ms (every third tick) the engine asks the agent for the colours grandMA3 computes for a console's LEDs:

* **Executor faders 201–210 and the master faders**: the colour of the executor's RGB LED (its object's
  appearance or type colour; half brightness when off). A **fixed** executor (Fix) stays on its fader when the page
  changes, and so does its colour: the plugin reports which executor is really on each fader and X key. `null` = no executor or no object (LED off), `"unknown"` =
  an object with its own LED logic that cannot be read without a console (e.g. the Grand master).
* **X keys**: the colour of their executor (291–298, 191–198) on the current page.
* **Dual encoders**: the inner and outer ring colours of encoders 1–5, as grandMA3 sets them for a console's
  encoder LEDs.

Fader and X key colours need the plugin's report (it names the current page); encoder colours do not. Changes go
to the apps as `colors`.

## Key backlights

Every 50 ms the engine reads grandMA3's key LED state through the agent (`keylights.py`): one bit per LED token,
set and flashed by grandMA3 itself. Each key shows one token (`virtual_keys.xml`: its `LedToken`, else the keyword
it gives without a modifier). So keys light exactly when grandMA3 lights them and flash when grandMA3 flashes
them, for example:

* Highlt, Solo, Freeze, Blind, Prvw while their mode is on;
* Clear while there is something to clear;
* Fixture while it is the default keyword;
* Update flashing when values can be updated; At with a filter active; Edit and Esc alternately in edit recipe
  mode.

| Key | Token | Key | Token | Key | Token |
|---|---|---|---|---|---|
| Prev | 152 | Go+ / Go+ (large) | 3 | Edit | 90 |
| Next | 151 | Pause / Pause (large) | 18 | Assign | 95 |
| Set | 160 | Go- / Go- (large) | 4 | Update | 84 |
| Up | 158 | >>> | 5 | Store | 83 |
| SelFix | 124 | <<< | 6 | + | 141 |
| Down | 159 | Learn | 9 | - | 142 |
| Menu | 323 | On | 7 | Thru | 148 |
| Highlt | 19 | Off | 8 | . | 149 |
| Solo | 21 | Move | 88 | At | 48 |
| Freeze | 134 | Copy | 86 | / | 150 |
| Prvw | 210 | Delete | 93 | Full | 268 |
| Blind | 135 | Align | 51 | Clear | 128 |
| Xkeys | 105 | Stomp | 49 | Esc | 47 |
| List | 211 | Help | 56 | U1 | 103 |
| Fixture | 277 | Select | 24 | U2 | 104 |
| Group | 301 | Goto | 16 | | |
| Sequ | 302 | Cue | 305 | Preset | 300 |

Keys without a token (numbers, Please, If, Oops, Channel, Time, Page ±) do not light. The result goes to the apps
as `keys` (`{"HIGHLIGHT": "on", …}`; a key not listed is dark).

## Hidden encoder bar

grandMA3 hands dual encoder events only to an encoder bar whose whole parent chain is visible. When no encoder bar
is visible (e.g. a full-screen window over it), the agent delivers encoder turns and encoder keys to the bar
anyway, and refreshes the hidden bar so its encoder LED colours stay current. See [agent](agent.md#hidden-encoder-bar).
