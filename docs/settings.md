# Settings file

OpenMidiEncoders keeps its settings and mappings in one JSON file (`config.py`):

| OS | Path |
|---|---|
| Windows | `%APPDATA%\OpenMidiEncoders\settings.json` |
| macOS | `~/Library/Application Support/OpenMidiEncoders/settings.json` |

It is written whenever something changes in the window (atomically: a `.tmp` file that replaces the old one).
Unknown keys are ignored when loading; a missing or unreadable file gives the defaults. Edit it only while
OpenMidiEncoders is not running.

| Key | Default | Set in | Meaning |
|---|---|---|---|
| `onboarding_done` | `false` | first-start setup | the setup has been finished or skipped |
| `follow_restarts` | `true` | grandMA3 page: *Connect automatically …* | connect by itself when exactly one grandMA3 runs, and follow it when it restarts |
| `api_port` | `47800` | Apps page: Port | the API port |
| `api_lan` | `false` | Apps page: *Allow apps on other computers* | listen beyond this computer |
| `api_all_networks` | `true` | Apps page: *All networks …* | every network, or only `api_networks` |
| `api_networks` | `[]` | Apps page | adapter names allowed when `api_all_networks` is false |
| `midi_inputs` | `[]` | MIDI page | the MIDI input ports listened to |
| `bindings` | `[]` | Mappings page | the MIDI mappings (below) |
| `close_to_tray` | `true` | Settings page | closing the window keeps OpenMidiEncoders running |
| `tray_hint_shown` | `false` | — | the "still running" message was shown once |

## A mapping in `bindings`

```json
{
  "action": "encoder:1:inner",
  "message": "cc",
  "number": 16,
  "channel": 1,
  "mode": "twos",
  "port": "nanoKONTROL2 1",
  "scale": 1.0,
  "enabled": true,
  "id": "3f9a1c2e"
}
```

| Field | Values |
|---|---|
| `action` | an [action id](actions.md) |
| `message` | `note`, `cc`, `pitchbend` |
| `number` | 0–127 (unused for pitch bend) |
| `channel` | 1–16, 0 = any |
| `mode` | `note`, `cc_button`, `twos`, `offset`, `sign`, `knob`, `step_up`, `step_down`, `absolute` ([MIDI mappings](midi.md#reads-as)) |
| `port` | a port name, `""` = any controller |
| `scale` | speed for relative modes |
| `enabled` | the *On* checkbox |
| `id` | 8 hex digits, unique per mapping |

Copying `settings.json` to another computer copies the mappings; port names may differ between computers and
between Windows and macOS (set *Controller* to *Any controller* to avoid that).
