# Architecture

```
                         ┌────────────────────────── OpenMidiEncoders (Python, one process) ──────────────────────────┐
 MIDI ports ──mido──► Inputs ──► Router (mappings, learn) ─┐
                                                           ├─► Engine ──post(events)──► Injector ──Frida RPC──► agent.js ─┐
 apps ──WebSocket──► ApiServer (aiohttp, own loop) ────────┘     │  ▲                     (status, attach,      in grandMA3│
       ◄── faders/colors/keys/ma/plugin ◄────────── emit ◄───────┘  │                      follow restarts)              │
                                                                     │                                                    │
                    FaderWriter ──inbox.txt──► Lua plugin (in the show) ──report.txt──► ReportReader ──plugin_line──►─┘ │
                    GUI (PySide6): window, onboarding, tray ◄── Events (Qt signals) ◄── engine / api / midi callbacks   │
                    Service ticker (50 ms): poll key LEDs, every 3rd tick LED colours ── Injector RPC ─────────────────┘
```

## Parts

| Module | Role |
|---|---|
| `__main__.py` | command line: the app, `--headless`, `--pid`, `--minimized`, `--version` |
| `service.py` | builds and wires everything (used by the GUI and headless mode); the ticker thread |
| `engine.py` | actions → grandMA3 input; grandMA3 state → listeners ([behaviour](behaviour.md)) |
| `controls.py` | the actions: ids, key codes, X key executors, catalogue ([actions](actions.md)) |
| `keylights.py` | grandMA3's key LED bits → key backlights |
| `ma/injector.py` | keeps the agent loaded in the chosen grandMA3; status; follows restarts |
| `ma/agent.js` | the native agent inside grandMA3 ([agent](agent.md)) |
| `ma/instances.py` | finds running grandMA3s (pid, version, show, macOS: attachable) |
| `ma/macos.py` | macOS: whether grandMA3 lets OpenMidiEncoders in; preparing / restoring it |
| `ma/plugin.py` | installs the plugin; `FaderWriter` (inbox) and `ReportReader` (report) |
| `ma/plugin/OpenMidiEncoders.lua` / `.xml` | the grandMA3 plugin ([plugin](plugin.md)) |
| `midi/ports.py` | MIDI input ports, re-plug handling |
| `midi/mapping.py` | mappings, value modes, the router, learn guesses ([MIDI](midi.md)) |
| `api/server.py` | the WebSocket API ([API](api.md)) |
| `network.py` | which addresses to listen on, adapters ([network](network.md)) |
| `config.py` | `settings.json` ([settings](settings.md)) |
| `gui/` | `app.py` (single instance, tray, scanner), `main_window.py`, `pages.py`, `mappings.py`, `parts.py`, `onboarding.py`, `widgets.py`, `theme.py`, `icon.py` |

## Threads

| Thread | Does |
|---|---|
| Qt GUI thread | the window; every engine / API / MIDI callback reaches it as a Qt signal (`widgets.Events`) |
| `injector` | attaches / re-attaches the agent, checks its status every second, follows a restarted grandMA3 |
| Frida's thread | Frida's own: delivers RPC replies and the *detached* event; the injector's callback only hands over (a callback that waited for a lock held by an RPC caller would deadlock) |
| `api` | the aiohttp event loop (WebSockets, broadcasts, network watching) |
| `api-input` | one worker that executes client messages in order (posting to grandMA3 blocks) |
| rtmidi callback threads | MIDI messages → router → engine |
| `ticker` | every 50 ms: key LEDs; every 150 ms: LED colours; plugin running changes; every 2 s: MIDI port refresh |
| `fader-writer` | every 20 ms: writes pending fader values and commands to the inbox; a `ping` every second while the inbox is empty |
| `plugin-report` | every 15 ms: reads `report.txt` and hands new reports to the engine |
| `scanner` (GUI) | every 2 s: running grandMA3 instances (for the picker and auto-connect) |

The engine is guarded by one re-entrant lock; listeners are called outside it where possible and their exceptions
are swallowed (a broken listener cannot stop input).

## Data flows

**A key from commandPad.** Browser → commandPad hub → API `press` → `ApiServer._handle` (worker thread) →
`Engine.press` → holders / double press / desk lock / executor mode → `Injector.post([['k', code, 1]])` → Frida RPC
`events` → `agent.js postKey` → a `DB::HWKeyEntry` posted into the Pult's hardware queue → grandMA3's Pult thread
executes it like a console key.

**A fader from MIDI.** rtmidi → `Inputs` callback → `Router.handle` → binding `absolute` → `Engine.set` →
`FaderWriter.set('f 201', 55.0)` → `inbox.txt` → the plugin (30 ms) → `SetFader`. grandMA3's level comes back in
`report.txt` → `ReportReader` → `Engine.plugin_line` → `faders` event → API → apps (not echoed to a source that set
the fader in the last 0.4 s).

**Backlights.** Ticker → `Engine.poll_keys` → `Injector.key_states` → agent reads BigCmdline's key handler bit
sets → `keylights.backlights` → `keys` event when changed → API, GUI.

**LED colours.** Ticker → `Engine.poll_colors` → items for faders 201–210, the masters and the X keys (paths from
the plugin's report) → `Injector.colors` → agent runs grandMA3's own LED colour code on its UI thread → `colors`
event when changed. Encoder colours come from the agent's `encoderLeds`.

## Headless mode

`OpenMidiEncoders --headless [--pid N]` runs the service without a window: settings are read from the same file,
the API and MIDI work, status lines (`[ma] …`, `[plugin] …`, notices, errors) are printed. Without `--pid` it needs
exactly one grandMA3 running. Stop it with Ctrl+C.

## What happens on quit

`Service.stop()`: MIDI ports close (held MIDI keys are released), the API closes every client (their held keys and
touches are released), the injector unloads the agent — the agent's `dispose` clears its touch frames and releases
held executor buttons — then the plugin report reader and the fader writer stop (pending fader values are written
first).
