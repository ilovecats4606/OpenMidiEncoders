# Troubleshooting

## grandMA3 page

| Status | Meaning | What to do |
|---|---|---|
| *No grandMA3 selected* | nothing chosen | Connect a running grandMA3, or turn on *Connect automatically* |
| *A grandMA3 instance could not be found running on this computer…* | no `app_gma3` process found | Start grandMA3 onPC on this computer. OpenMidiEncoders cannot work with grandMA3 on another computer |
| *Connecting to PID n* (amber) | attaching | Wait a second |
| *grandMA3 is starting* | attached, but grandMA3 has no console input yet | Wait until grandMA3 has loaded its show |
| *This grandMA3 version is not supported (supported: 2.5.1.1)* | the agent's profiles do not fit this build | Use grandMA3 onPC 2.5.1.1 |
| *Version x is not supported* (in the list) | another grandMA3 version | — |
| *Needs to be prepared once* / *macOS does not let OpenMidiEncoders into this grandMA3…* (macOS) | grandMA3's hardened runtime keeps other programs out | **Prepare…**, then quit and restart grandMA3 ([details](install-macos.md#prepare-grandma3-once)) |
| *grandMA3 has quit* / *grandMA3 is not running* | the process ended | With *Connect automatically*, OpenMidiEncoders follows the next grandMA3 when exactly one runs |
| *Could not connect: …* | Frida could not attach for another reason | See the message; on Windows, antivirus may block it |

## Status bar errors ("Not sent to grandMA3: …")

| Error | Meaning |
|---|---|
| *grandMA3 not ready* | no live Pult (starting, or a show is loading) |
| *unsupported grandMA3 build: …* | profile mismatch |
| *no virtual key n* | grandMA3 has no key with that code (should not happen for the listed keys) |
| *grandMA3 is busy* | the last 16 executor key presses have not run yet (a modal dialog, a long operation) |
| *grandMA3 is holding hardware keys back* | grandMA3 is in a state where it does not take hardware keys (e.g. a dialog that captures keys) |
| *grandMA3 command line not found* | BigCmdline did not check out; try again after the show loaded |
| *executor keys not available in this grandMA3 build* | the key step's signatures do not match; the plugin fallback is used |
| *touch frame not available in this grandMA3 build* | the touch frame's signatures do not match (cosmetic) |
| *alloc* | grandMA3's allocator returned nothing |
| *executor unavailable* | the agent's own code could not be set up (position-independence check failed) |

## Things that do not work

| Symptom | Cause |
|---|---|
| Faders do nothing; apps' faders do not follow grandMA3 | the plugin is not running (`Plugin "OpenMidiEncoders"`); it must run after every show load |
| Fader and X key colours missing in apps | the plugin's report names the page; start the plugin |
| MA + MA + Pause does nothing | needs the plugin; or the app switched it off (commandPad: *MA + MA + Pause locks the desk*) |
| Preset twice gives FeatureGroup instead of Attribute | the plugin's MA key fix runs when the plugin starts |
| Encoder turns do nothing while a window covers the encoder bar | should work through the hidden-bar path; if not, show the encoder bar once |
| A MIDI controller does nothing | is it ticked on the MIDI page and *Listening*? Does the monitor show its messages and a mapping in *Mapped to*? Is the mapping *On*? |
| A MIDI port shows an error | another program has it open (Windows MIDI ports are exclusive) |
| An encoder turns too fast / slow | change *Speed* or *Reads as* of the mapping |
| commandPad says OpenMidiEncoders is not running | is OpenMidiEncoders running on the same computer as commandPad's address points to? Port 47800 free? |
| *API port 47800 is not free* | another program (or a second OpenMidiEncoders from source) uses the port; change it on the Apps page and in the app |
| macOS: grandMA3 crashed after a Frida tool (frida-trace, the REPL) was used on it | Frida leaves two redirects behind on macOS ([details](macos-port.md#fridas-leftover-redirects-fixed)); OpenMidiEncoders and its dev tools remove them, other tools do not. Restart grandMA3 |
| macOS: a MIDI controller plugged in later is not found | fixed in this version (one MIDI thread); otherwise restart OpenMidiEncoders |
| An app on another computer cannot connect | *Allow apps on other computers* on? The right network ticked? Firewall? |

## Logs

Run `OpenMidiEncoders --headless` from a terminal to see the status lines (`[ma]`, `[plugin]`, notices, errors). On
Windows the packaged app has no console; run it from source for full tracebacks.
