# The app API

Apps (commandPad, your own scripts) never talk to grandMA3. They connect to OpenMidiEncoders' API, send
[actions](actions.md) and get grandMA3's state back. Implementation: `api/server.py` (aiohttp).

## Endpoints

| URL | What |
|---|---|
| `http://<host>:47800/` | JSON info: `{"app": "OpenMidiEncoders", "version": "0.0.1", "api": 1, "ws": "/ws"}` |
| `ws://<host>:47800/ws` | the WebSocket API (JSON text messages) |

The port is set on the Apps page (default **47800**). By default the API listens on `127.0.0.1` only; see
[Network access](network.md) for other computers. There is no authentication: anyone who can reach the port can
press keys in grandMA3, which is why other computers are off by default.

The server sends WebSocket pings every 10 s (`heartbeat=10`) and closes a connection that does not answer.

## Messages to OpenMidiEncoders

| Message | Meaning | Reply on success |
|---|---|---|
| `{"type": "hello", "name": "commandPad", "version": "0.0.1"}` | names the app (shown on the Apps page and in the status bar; up to 40 characters) | none |
| `{"type": "press", "action": "key:STORE"}` | press a key / executor key / encoder key | none |
| `{"type": "release", "action": "key:STORE"}` | release it | none |
| `{"type": "turn", "action": "encoder:1:inner", "clicks": 3}` | turn by signed detents | none |
| `{"type": "set", "action": "fader:201", "value": 0.5}` | move a fader to 0…1 (clamped) | none |
| `{"type": "touch", "action": "fader:201", "down": true}` | a finger on (`true`) / off (`false`) a fader: the touch frame | none |
| `{"type": "options", "deskLock": false}` | whether MA + MA + Pause from this app toggles the desk lock (default `true`) | none |
| `{"type": "press", "action": "featuregroup:4"}` | selects in grandMA3's encoder bar: `featuregroup:<n>`, `layergroup:<values\|phaser\|steps>`, `layer:<Layer>`, `encoderpage:<next\|prev\|n>` (on the press; needs the plugin) | none |
| `{"type": "actions"}` | the action catalogue | `{"type": "actions", "actions": [{"id", "label", "group", "input"}, …]}` |

Anything that cannot be done is answered **to the sender only**:

```json
{"type": "rejected", "action": "fader:201", "reason": "…"}
```

Reasons include `unknown action 'x'`, `executor 600 out of range (101..499)`, `key:STORE cannot be turned`,
`fader:201 takes press/release or turns, not a value`, `encoder:1:inner is not a key`, `key:GO is not a fader`,
`Executor keys and X keys need the OpenMidiEncoders plugin in grandMA3`, `The desk lock (MA + MA + Pause) needs the
OpenMidiEncoders plugin in grandMA3`, and `unknown message type 'x'`. Invalid JSON and non-object messages are
ignored.

Input that is valid but cannot be delivered right now (grandMA3 not connected, busy) is **not** rejected; it shows
as *Not sent to grandMA3: …* in OpenMidiEncoders' status bar. Check the `ma` state before relying on input.

### Order

Messages are handled one at a time, in the order received, on a single worker thread (posting to grandMA3 is a
blocking call), so a press always reaches grandMA3 before its release.

### Disconnecting

When an app disconnects, everything it holds is released (keys, executor keys) and every fader it touches is let
go; its desk lock option is forgotten.

## Messages from OpenMidiEncoders

| Message | When |
|---|---|
| `{"type": "welcome", "app": "OpenMidiEncoders", "version": "0.0.1", "api": 1, "state": {...}}` | right after connecting |
| `{"type": "ma", "state": "connected", "text": "Connected to grandMA3 2.5.1.1 (PID 1234)", "pid": 1234, "version": "2.5.1.1"}` | grandMA3's connection changed |
| `{"type": "plugin", "running": true, "version": "0.0.1"}` | the plugin started or stopped reporting |
| `{"type": "faders", "values": {"fader:201": 0.5, "fader:202": null}}` | fader positions changed (only the changed ones) |
| `{"type": "colors", "faders": {...}, "encoders": {...}, "keys": {...}}` | LED colours changed (the whole set) |
| `{"type": "keys", "lit": {"HIGHLIGHT": "on", "UPDATE": "on"}}` | key backlights changed (the whole set) |
| `{"type": "rejected", "action": "...", "reason": "..."}` | one of this app's messages could not be done |

### `welcome.state`

```json
{
  "ma": {"state": "connected", "text": "...", "pid": 1234, "version": "2.5.1.1"},
  "plugin": {"running": true, "version": "0.0.1"},
  "faders": {"fader:201": 0.5, "fader:202": null, "fader:special:1": 1.0},
  "colors": {"faders": {...}, "encoders": {...}, "keys": {...}},
  "keys": {"FIXTURE": "on"}
}
```

### `ma.state`

| State | Meaning |
|---|---|
| `off` | no grandMA3 chosen |
| `connecting` | attaching to the chosen grandMA3 |
| `starting` | attached, grandMA3 not ready yet (no Pult) |
| `connected` | input works |
| `unsupported` | another grandMA3 version (the agent's profiles do not fit) |
| `lost` | the chosen grandMA3 quit (OpenMidiEncoders follows a restart when *Connect automatically* is on) |
| `locked` | macOS: this grandMA3 does not let OpenMidiEncoders in yet (prepare it) |
| `error` | attaching failed for another reason (`text` says why) |

### `faders.values`

Keys are fader action ids: `fader:201` … `fader:210`, `fader:special:1`, `fader:special:2`. Values are 0…1, or
`null` when the executor has nothing assigned (show the fader at 0). A fader an app just moved is not echoed back
to that app for 0.4 s.

### `colors`

```json
{
  "faders":   {"fader:201": "#a67d00", "fader:202": null, "fader:special:1": "unknown"},
  "encoders": {"1": {"inner": "#ff8000", "outer": null}, "2": {...}, ...},
  "keys":     {"X1": "#a67d00", "X9": null}
}
```

`#rrggbb` is grandMA3's colour for that LED, `null` = off (no executor, or no object on it), `"unknown"` = an
object with its own LED logic that cannot be computed without a console. Fader and X key colours are present only
while the plugin reports the page.

### `encoderbar`

grandMA3's encoder bar, from the plugin's report; sent when it changes and in `welcome.state.encoderBar` (`null` while
the plugin does not report it):

```json
{"type": "encoderbar",
 "groups": [{"no": 1, "name": "Dimmer"}, {"no": 2, "name": "Position"}, {"no": 4, "name": "Color"}],
 "group": 2, "feature": "PanTilt", "layerGroup": "values", "layer": "Absolute",
 "encoders": [{"attribute": "P", "value": "50.0"}, {"attribute": "T", "value": ""}],
 "bank": 2, "page": 1, "pages": 1}
```

`groups`: the feature groups the patch uses (grandMA3's tabs); `group`: the active one's number; `layerGroup`:
`values` (Values and Timings), `phaser` (Phaser Overall) or `steps` (Phaser Steps); `encoders`: the attributes on dual
encoders 1–4 on the encoder page shown, with their programmer values for the first selected fixture (empty: not
programmed); `bank`, `page`, `pages`: the feature group's encoder bank and which of its pages is shown (grandMA3's
"Gobo 1 of 2").

### `keys.lit`

Key names as in `key:<NAME>` (`HIGHLIGHT`, `UPDATE`, `MA1`, `MA2`, …) with `"on"`. grandMA3 flashes a key by
switching it on and off, so a flashing key appears and disappears in successive messages (read every 50 ms).

## A minimal client (Python)

```python
import asyncio, json, aiohttp

async def main():
    async with aiohttp.ClientSession() as s, s.ws_connect("ws://127.0.0.1:47800/ws") as ws:
        await ws.send_json({"type": "hello", "name": "my script"})
        print(await ws.receive_json())                      # welcome
        await ws.send_json({"type": "press", "action": "key:CLEAR"})
        await ws.send_json({"type": "release", "action": "key:CLEAR"})
        await ws.send_json({"type": "turn", "action": "encoder:1:inner", "clicks": 3})
        await ws.send_json({"type": "set", "action": "fader:201", "value": 0.75})
        async for msg in ws:
            print(msg.data)

asyncio.run(main())
```

`dev/api_try.py` is a similar ready-made test client.

## Versioning

`api` is 1. A client should check `welcome.api` and stop when it does not speak that version (commandPad shows
*This OpenMidiEncoders version does not fit this commandPad*).
