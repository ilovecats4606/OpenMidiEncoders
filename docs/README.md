# OpenMidiEncoders documentation

OpenMidiEncoders (OME) gives grandMA3 onPC real console input from MIDI controllers and from apps such
as [commandPad](../../commandpad/docs/README.md): every console key, the executor keys and X keys, the
dual encoders and their keys, the level wheel, the executor knobs and the faders. It reads back what
grandMA3 shows on a console's LEDs (fader and X key colours, encoder ring colours, key backlights) and the
fader positions, and passes them to the apps. It is the only program that talks to grandMA3.

It runs on the computer that runs grandMA3 onPC 2.5.1.1: Windows 10/11 x64, or macOS on Apple Silicon.

## Using OpenMidiEncoders

| Document | What it covers |
|---|---|
| [Installing on Windows](install-windows.md) | Setup, first start, the plugin, starting with Windows |
| [Installing on macOS](install-macos.md) | The .dmg, Gatekeeper, preparing grandMA3 once, permissions, what differs from Windows |
| [The window](window.md) | Every page, card, button and status light: grandMA3, MIDI, Mappings, Apps, Settings, the first-start setup, the tray / menu bar icon |
| [MIDI mappings](midi.md) | Controllers, learning a mapping, every "Reads as" mode, speed, ports that change number, the monitor |
| [Actions](actions.md) | Every action id (`key:STORE`, `execkey:201`, `encoder:1:inner`, `fader:201`, …), the key codes and what each action does in grandMA3 |
| [How keys, encoders and faders behave](behaviour.md) | Console behaviour OME reproduces: held keys from several sources, double presses, the two MA keys and the desk lock, executor buttons, pressed turns, faders and the touch frame, LEDs and backlights |
| [The app API](api.md) | The WebSocket API on port 47800: every message both ways, ordering, errors, release on disconnect |
| [Network access](network.md) | This computer only, every network, or chosen networks; how adapters are followed |
| [Settings file](settings.md) | Every field of `settings.json` and where it is |
| [Troubleshooting](troubleshooting.md) | What each status and error means and what to do |

## How it works inside

| Document | What it covers |
|---|---|
| [Architecture](architecture.md) | The parts (service, engine, injector, agent, plugin, MIDI, API, GUI), their threads and the data flows |
| [The agent](agent.md) | The native code OME loads into grandMA3 with Frida: hardware input, executor buttons, the touch frame, LED colours, key LEDs; build profiles and every safety check; Windows and macOS |
| [The plugin](plugin.md) | The Lua plugin inside the show: the inbox and report files, faders, the desk lock, the MA key fix, updating it |
| [The macOS port](macos-port.md) | How the macOS build of grandMA3 differs inside, how the macOS profile was found, what was verified live |
| [Development](development.md) | Running from source, tests, the live check, dev tools, building the Windows installer and the macOS .app / .dmg |

## At a glance

```
 MIDI controllers ──MIDI in──┐                       ┌──hardware input, executor buttons, touch frame (agent)─► grandMA3 onPC
                             ├──► OpenMidiEncoders ──┼──plugin inbox (file)───────────────────────────────►  (this computer)
 commandPad, other apps ─────┘   (this computer)     ◄──plugin report (file)───────────────────────────────
      ▲   WebSocket API (47800)                      ◄──LED colours, key LEDs (agent reads)────────────────
      └─── fader positions, LED colours, key backlights, status
```

| Channel | Direction | Carries |
|---|---|---|
| Hardware input (agent) | OME → grandMA3 | console keys, dual encoders and their keys, level wheel, executor knobs |
| Executor buttons (agent) | OME → grandMA3 | executor keys 1xx–4xx, X keys |
| Touch frame (agent) | OME → grandMA3 | the white frame around a touched fader's executor |
| Plugin inbox (file) | OME → grandMA3 | executor and master fader positions, the desk lock |
| Plugin report (file) | grandMA3 → OME | fader page, fader positions, the command line's first word, plugin version |
| LED colours, key LEDs (agent) | grandMA3 → OME | fader / X key / encoder LED colours, key backlights |
| MIDI in | controllers → OME | your mappings |
| App API (WebSocket 47800) | apps ↔ OME | actions in; positions, colours, backlights, status out |