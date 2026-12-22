# OpenMidiEncoders
## An API to interact with grandMA3 onPC to send hardware events.

Works with grandMA3 onPC **2.5.1.1** on Windows 10/11 (x64) and macOS (Apple Silicon)

OpenMidiEncoders lets MIDI controllers and apps using the OME API such as [commandPad](https://github.com/ilovecats4606/commandPad) work grandMA3 onPC
like console hardware: every console key, the executor keys and X keys, the dual encoders and their keys,
the level wheel, executor knobs and faders.

```
 MIDI controllers ──MIDI in──┐                       ┌──hardware input, touch frame (agent)─► grandMA3 onPC
                             ├──► OpenMidiEncoders ──┼──plugin inbox (file)────────────────►  (this PC)
 commandPad, other apps ─────┘    (this PC)          ◄──plugin report (file)────────────────
      ▲   WebSocket API (47800)                      ◄──LED colours, key LEDs (agent reads)──
      └─── fader positions, LED colours, key backlights, status
```

Full documentation of every feature, setting, message and internal mechanism are located in the [docs here](docs/README.md).
.

## I don't care about it, how do I install it and make it work?
Windows: [Installation guide for Windows](docs/install-windows.md)

macOS: [Installation guide for macOS](docs/install-macos.md)

Note that installation on Windows only requires Administrator for Firewall (optional) and installation on macOS requires administrator to resign grandMA3.
## How OpenMidiEncoders talks to grandMA3

Two pieces live inside grandMA3 - a Frida agent, and a Plugin.

* **The agent** (`ma/agent.js`) is loaded into `app_gma3.exe` with Frida when OpenMidiEncoders connects.
  It never changes or hooks any code: it simply posts the hardware events a console's drivers
  post, presses executor buttons through grandMA3's own key step, shows the touch frame of a touched fader
  and reads LED state.
* **The plugin** (`ma/plugin/OpenMidiEncoders.lua`) is a Lua plugin you import into the show once and
  start after every show load or grandMA3 start. It does what has no hardware event: faders and the desk
  lock.

| Channel | Direction | Carries | How |
|---|---|---|---|
| **Hardware input** | OME → grandMA3 | Console keys, the dual encoders and their keys, the level wheel, the executor knobs | The agent posts `DB::HWKeyEntry` (key code + state: press, release, double press, release after a turn) and `DB::HWEncoderEntry` (encoder type + detents; executor knobs name their executor) into the Pult hardware input queue |
| **Executor buttons** | OME → grandMA3 | Executor keys 1xx–4xx, Xkeys | A console's executor button press is a `DB::HWKeyEntry` (key `EXEC`, or the Xkey, naming its executor) that first goes through grandMA3's hardware key step, to determine if it is to be treated as an Executor or Command key. The agent runs that same step on grandMA3's UI thread with its own button record per key (the step keeps its decision there for the release), after checking every object it hands over; grandMA3 then queues the key itself. |
| **Plugin inbox** | OME → grandMA3 | Executor and master fader positions, the desk lock (executor keys only without executor buttons) | OME writes lines to `gma3_library/OpenMidiEncoders/inbox.txt`and the plugin takes them every 30 ms  and `ping` every second while the inbox is empty (OME is running). |
| **Plugin report** | grandMA3 → OME | Plugin version, current fader page, positions of executor faders 201–210 and the master faders (none for an empty executor), the first word of the command line | The plugin writes one line to `gma3_library/OpenMidiEncoders/report.txt` every 30 ms when something changed and at least once a second, only while OME is running (something came into the inbox in the last 3 s) and OME reads it every 15 ms. |
| **Touch frame** | OME → grandMA3 | A finger on a fader causes grandMA3's white frame around the executor, as for a touched console fader | grandMA3 keeps one "touched" bit per executor fader (`ExecutorKeyStatus`), which its executor displays draw as the white frame; a console sets it from its fader's touch sensor. The agent sets and clears that bit, on grandMA3's UI thread and only after checking it is the right object, and clears whatever it set when it is unloaded (also when OpenMidiEncoders is closed or killed). |
| **LED colours** | grandMA3 → OME | The colours grandMA3 gives a console's fader LEDs, X key LEDs (their executors) and dual encoder LEDs | The agent runs grandMA3's own executor LED colour code on its UI thread, and reads the encoder LED colours grandMA3 keeps for a console. |
| **Key LEDs** | grandMA3 → OME | Key backlights | The agent reads grandMA3's key handler: one bit per LED token, set and flashed by grandMA3 itself, and which keys are held. |
| **MIDI in** | controllers → OME | Input from the controllers you choose, through your mappings | mido + python-rtmidi |
| **OME API** | apps ↔ OME | Apps send actions; they get fader positions, LED colours, key backlights and status back | WebSocket on port 47800 on this PC only, unless you allow apps on other computers, on every network or only on the networks allowed. |

Because the agent runs inside `app_gma3.exe`, OpenMidiEncoders has to run on the PC running grandMA3. However, apps utilising OME API are free to run on any other machine, provided a network connection is present between them.

### What goes which way

| Input or feature | Path |
|---|---|
| Console keys (Store, Please, numbers, Esc, Clear, Oops, U1/U2, Page ±, Prev/Next, Go/Pause, …) | hardware input |
| Menu / Prvw / Help pressed twice quickly | hardware input, as a double press |
| The two MA keys `key:MA1`, `key:MA2` | hardware input (grandMA3 onPC has one MA key without a Command Wing, both press it) |
| MA + MA + Pause | plugin `lock` (an app can switch this off for its own keys) |
| Executor keys 1xx–4xx, X keys X1–X16 (executors 291–298 / 191–198) | hardware input |
| Dual encoder rings, their keys, level wheel | hardware input |
| Executor knobs 2xx–4xx, X knobs, Grand knob | hardware input (an executor encoder event names its executor) |
| Executor faders 201–210, master faders | plugin `f` / `sf`; positions come back in the report (motor faders in apps) |
| Fader and X key LED colours, encoder LED colours | agent (LED colours) |
| Key backlights | agent (key LEDs) |
| Touching a fader (grandMA3's white touch frame around the executor) | agent (touch frame): on while any source touches the fader |

### Keys like a console

* **Double press -** A quick second press (within 0.4 s) of Menu, Prvw or Help is sent as a double press, like a console's driver does: Menu twice saves the show, Prvw twice toggles Preview mode, Help twice  shows the help overlay.
* **Two MA keys -** `key:MA1` and `key:MA2` both press grandMA3's MA key once, because onPC only has one if a Command Wing is not connected. Held together, Pause toggles the desk lock (the plugin presses the keyboard's Pause key).
* **Backlights.** grandMA3 keeps the state of every key LED: one bit per LED token, and each key shows one token (`virtual_keys.xml`: its `LedToken`, else the keyword it gives). OpenMidiEncoders reads those bits, so keys light exactly when grandMA3 lights them, and flash when grandMA3 flashes them: Highlt, Solo, Freeze, Blind and Prvw while their mode is on, Clear while there is something to clear, Fixture while it is the default keyword, Update flashing when values can be updated, At with a filter, Edit and Esc alternately in edit recipe mode, etc.

## MIDI mappings

| Reads as | For | Meaning |
|---|---|---|
| Note on / off | keys | velocity > 0 presses, note off or velocity 0 releases |
| CC on / off | keys | value > 0 presses, 0 releases |
| Relative: 1 up, 127 down | encoders, wheel, knobs | two's complement (1..63 up, 127..65 down) |
| Relative: 65 up, 63 down | | offset (64 = no change) |
| Relative: 1 up, 65 down | | sign bit |
| Knob 0–127, turns by the change | | an absolute knob used as an encoder |
| One step up / down per message | | buttons or notes as steps |
| Position 0–127 | faders | CC value, or pitch bend 0..16383 |

*Speed* multiplies relative steps (fractions are carried over). A port matches by its name even when
Windows gives a re-plugged controller a new number.

## Actions and the app API

Every input (a MIDI mapping, an app) names an action:

| Action | Input | Example |
|---|---|---|
| `key:<NAME>` | press / release | `key:STORE`, `key:NUM7`, `key:MA1`, `key:MA2` (`key:MA` = `key:MA1`), `key:X1` |
| `execkey:<executor>` | press / release | `execkey:201` (101–110, 201–210, 301–310, 401–410) |
| `encoder:<1-5>:inner`, `encoder:<1-5>:outer` | turn (detents) | `encoder:1:inner` |
| `encoder:<1-5>:key` (inner knob pressed), `encoder:<1-5>:outerkey` (round key) | press / release | |
| `wheel` | turn | level wheel, 256 detents per turn |
| `knob:<executor>`, `knob:special:5` (Grand knob) | turn | `knob:301` |
| `fader:<executor>`, `fader:special:1` / `2` | set 0..1; touch on / off | `fader:201` |

The API is a WebSocket at `ws://<this PC>:47800/ws`, JSON messages (see `api/server.py`):

```
→ {"type": "hello", "name": "commandPad", "version": "0.0.1"}
→ {"type": "press" | "release", "action": "key:STORE"}
→ {"type": "turn", "action": "encoder:1:inner", "clicks": 3}
→ {"type": "set", "action": "fader:201", "value": 0.5}
→ {"type": "touch", "action": "fader:201", "down": true}   a finger on / off a fader: the touch frame
→ {"type": "options", "deskLock": false}              MA + MA + Pause from this app: just keys
→ {"type": "actions"}                                  the catalogue
← {"type": "welcome", "app": "OpenMidiEncoders", "version": "0.0.1", "api": 1, "state": {...}}
← {"type": "ma", "state": "connected", "text": ..., "pid": ..., "version": ...}
← {"type": "plugin", "running": true, "version": ...}
← {"type": "faders", "values": {"fader:201": 0.5, "fader:202": null}}   null: no executor (at 0);
                                                       not echoed to the app that just moved the fader
← {"type": "colors", "faders": {...}, "encoders": {...}, "keys": {"X1": "#a67d00"}}
← {"type": "keys", "lit": {"HIGHLIGHT": "on", "UPDATE": "on"}}   key backlights (flashing = on and off)
← {"type": "rejected", "action": ..., "reason": ...}   to the sender only (e.g. "... need the plugin")
```

A key held (or a fader touched) from two sources is pressed once and released when the last lets go;
everything an app holds or touches is released when it disconnects. Turning a dual encoder while one of
its keys is held is a "pressed" turn, and the key's release then tells grandMA3 it was used for turning
(no calculator).

## Development

```
pip install -r requirements-dev.txt
set PYTHONPATH=src
python -m openmidiencoders                 the app
python -m openmidiencoders --headless      no window (--pid N to choose grandMA3)
python -m pytest tests                     unit and integration tests (fakes for grandMA3 and Frida)
python tests/live/live.py [ws://localhost:8090/sync]
                                           live check: grandMA3 + OpenMidiEncoders + commandPad running,
                                           the plugin and dev/bridge.lua started in grandMA3 (see dev/ma.sh)
powershell -File installer/build-bootloader.ps1   compile PyInstaller's bootloader (once; see below)
powershell -File installer/build.ps1       installer/output/OpenMidiEncoders-<version>-setup.exe
installer/macos/build.sh                   macOS: build/dist/OpenMidiEncoders.app and installer/output/*.dmg
```

**Antivirus/malware note:**

PyInstaller ships a prebuilt launcher stub which bytes are shared with many apps, so Windows Defender's content model may flag apps built with it as a false positive. `installer/build-bootloader.ps1` compiles PyInstaller's bootloader from source (needs the Microsoft C++
build tools) and installs it over the shipped one, giving the built `.exe` unique launcher bytes.

There was also a behaviour flag - this was reported to Microsoft and has been removed. The version uploaded was an older development version which hash does not match the latest release - so if you encounter any warning please let me know and I will resubmit it.

```
src/openmidiencoders/
  controls.py        the actions (ids, key codes from grandMA3 2.5.1.1, X key executors)
  engine.py          actions → grandMA3 input (double press, desk lock, executor keys); grandMA3 state →
                     listeners (fader positions, LED colours, key backlights)
  keylights.py       key backlights: grandMA3's key LED bits → keys
  network.py         which networks apps on other computers may connect from
  service.py         wires injection, plugin, engine, MIDI and the API together
  config.py          settings (%APPDATA%/OpenMidiEncoders/settings.json)
  ma/                injector.py + agent.js (hardware input, executor buttons, touch frame, LED colours, key LEDs), plugin.py +
                     plugin/ (inbox, report, the plugin itself), instances.py (running grandMA3s)
  midi/              mapping.py (bindings, value modes, MIDI learn), ports.py
  api/server.py      the WebSocket API
  gui/               window, onboarding, pages, theme
dev/                 api_try.py, midi_send.py, gui_shots.py, bridge.lua + ma.sh (run Lua in grandMA3),
                     frida_run.py, agent_call.py (load a Frida script / the agent on its own; not while
                     OpenMidiEncoders runs: two Frida sessions ending together can crash grandMA3)
tests/               pytest; live/live.py
installer/           PyInstaller spec, Inno Setup script, build.ps1
```


## Attribution

If you use, modify, or redistribute OpenMidiEncoders, I would love it if you put the original repo link:

**Original project:** [OpenMidiEncoders](https://github.com/ilovecats4606/OpenMidiEncoders)

(If you *really* don’t want to, that’s okay! :)

I would also prefer if your software was open source and free. I created OpenMidiEncoders because a lot of similar alternatives were closed source and paid and I would love all apps built on, and using the OME API, to be open source and free :)

I’d also love it if, you used OpenMidiEncoders to build your app, or you built your app in the OME API, you would contact me and tell me about it! I’d love to see how my projects are being used in the real world!!

Contributions and improvements are welcome! I am super open to PRs ;)
