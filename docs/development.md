# Development

## Running from source

OpenMidiEncoders is single-instance per user: quit an installed copy before running from source.

```
pip install -r requirements-dev.txt          # Python 3.11+ (macOS: 3.13 from python.org works)
```

Windows (PowerShell):

```
$env:PYTHONPATH = "src"
python -m openmidiencoders                  # the app
python -m openmidiencoders --headless       # no window (--pid N chooses grandMA3)
```

macOS:

```
PYTHONPATH=src python3 -m openmidiencoders
```

On macOS the grandMA3 you test with must be prepared ([Installing on macOS](install-macos.md#prepare-grandma3-once)),
or use a prepared copy (see [The macOS port](macos-port.md#a-prepared-copy-for-development)).

Pinned dependencies (`requirements.txt`): PySide6 6.11.2, aiohttp 3.14.5, mido 1.3.3, python-rtmidi 1.5.8,
frida 17.15.4. `requirements-dev.txt` adds pytest, pyflakes and PyInstaller 6.22.3.

## Tests

```
python -m pytest tests          # unit and integration tests; fakes for grandMA3, Frida, the plugin and MIDI
python -m pyflakes src tests
```

The tests run on Windows and macOS. They cover the actions and key codes (against grandMA3's own enum dump in
`tests/fixtures`), the engine's key rules, executor modes, desk lock and faders, the injector's attach / follow /
lost logic with a fake Frida, the plugin report and inbox, settings, the API end to end over a real WebSocket, MIDI
modes and learn guesses, key backlights and the network access rules.

### The live check

`tests/live/live.py [ws://localhost:8090/sync]` drives grandMA3 end to end through commandPad and
OpenMidiEncoders and checks the result in grandMA3. It needs:

* grandMA3 running with a test show, OpenMidiEncoders connected, the plugin running;
* commandPad running (its `/sync` WebSocket);
* `dev/bridge.lua` started in grandMA3, so the check can read grandMA3's state:
  `Lua "dofile('<repo>/dev/bridge.lua')"`.

`dev/bridge.lua` polls `dev/cmd.lua` every 100 ms, runs it and writes the result to `dev/out.txt`;
`dev/ma.sh file.lua` (or `echo 'code' | dev/ma.sh`) sends Lua to it and prints the answer (`P(...)` prints back).

## Dev tools

| Tool | Use |
|---|---|
| `dev/api_try.py` | a small API client: press a key, turn an encoder, set a fader |
| `dev/midi_send.py` | sends MIDI messages to a port (to test mappings without a controller) |
| `dev/gui_shots.py` | renders every page of the window to PNGs |
| `dev/bridge.lua`, `dev/ma.sh` | run Lua in grandMA3 from a shell |
| `dev/frida_run.py <script.js> [s]` | load any Frida script into grandMA3 and print what it sends |
| `dev/agent_call.py '<events>' …` | load the agent on its own and post events (not while OpenMidiEncoders runs) |

## Building

### Windows installer

```
powershell -File installer/build-bootloader.ps1   # once per PyInstaller install (see below)
powershell -File installer/build.ps1              # installer/output/OpenMidiEncoders-<version>-setup.exe
```

`build.ps1` writes the icon (`python -m openmidiencoders.gui.icon installer/OpenMidiEncoders.ico`), runs PyInstaller
with `installer/OpenMidiEncoders.spec` (one folder in `build/dist/OpenMidiEncoders`, with `agent.js`, the plugin
and `check.svg`, without Qt parts a widgets app does not need) and Inno Setup 6 with
`installer/OpenMidiEncoders.iss`.

#### The PyInstaller bootloader (Windows)

PyInstaller ships a prebuilt launcher stub shared by countless apps, so Windows Defender's content model flags
apps built with it as a false positive. `installer/build-bootloader.ps1` compiles PyInstaller's bootloader from
source (Microsoft C++ build tools) and installs it over the shipped one, giving the `.exe` unique launcher bytes.
Run it once after installing or upgrading PyInstaller. It changes no application code.

### macOS app and disk image

On the Mac the build is for (it builds that Mac's architecture):

```
PYTHON=/path/to/python3 installer/macos/build.sh
```

Without the Ko-fi link in Settings → About: `powershell -File installer/build.ps1 -NoKofi` (Windows) or
`NO_KOFI=1 installer/macos/build.sh` (macOS). The build script sets `KOFI = False` in `src/openmidiencoders/build_options.py`
for the build and puts the file back afterwards; when running from source, edit that file.

It needs the Xcode command line tools (`iconutil`, `codesign`, `hdiutil`) and `pip install -r requirements-dev.txt`.
Steps:

1. `python -m openmidiencoders.gui.icon build/OpenMidiEncoders.iconset` renders the icon at every size, `iconutil`
   makes `build/OpenMidiEncoders.icns`;
2. PyInstaller with `installer/macos/OpenMidiEncoders.spec` → `build/dist/OpenMidiEncoders.app` (bundle id
   `org.openmidiencoders.OpenMidiEncoders`, minimum macOS 12, local network usage text);
3. an ad-hoc signature over the whole bundle (`codesign --force --deep --sign -`);
4. `installer/output/OpenMidiEncoders-<version>-macos-<arch>.dmg` with the app and a link to Applications.

There is no Developer ID signature or notarisation (that needs an Apple Developer account); users open the app
once with right-click → Open ([Installing on macOS](install-macos.md#install)).

## Changing the agent

* Keep the rules in [The agent](agent.md#rules-it-keeps): no hooks, check every object, run on the UI thread,
  never free memory grandMA3 may still use.
* Every address belongs in `PROFILES`. Add signatures for every function you call and check vtables before use.
* After any change, test live on both platforms: a mistake in the agent crashes grandMA3. Shipped code must never
  crash grandMA3; dev experiments may.
* A new grandMA3 version needs a new profile per platform. The current ones were found as described in
  [The macOS port](macos-port.md#how-the-macos-profile-was-found).
