# The window

The window has a navigation column on the left (grandMA3, MIDI with Mappings under it, Apps, Activity, Settings), the
page on the right and a status bar at the bottom. Closing the window does not quit OpenMidiEncoders (unless that is switched
off in Settings): it keeps running in the **notification area** (Windows) or the **menu bar** (macOS), so
controllers and apps keep working.

## Navigation and status lights

Each page name has a small light:

| Page | Green | Amber | Red | Grey |
|---|---|---|---|---|
| grandMA3 | connected | connecting, grandMA3 starting, or (macOS) grandMA3 has to be prepared | not supported, lost, error | not connected |
| MIDI | at least one chosen controller is open | controllers are chosen but none is open | — | no controller chosen |
| Apps | at least one app is connected | — | — | no app connected |

The lights are refreshed every second (controllers and apps come and go) and on every grandMA3 status change.
Under the list: the version.


## Status bar

The status bar shows **notices and errors** for 6 seconds (every input is listed on the [Activity page](#activity-page)):
  * notices (grey), e.g. *"Executor keys and X keys need the OpenMidiEncoders plugin in grandMA3"* (only when the
    agent's executor buttons are not available), *"The desk lock (MA + MA + Pause) needs the OpenMidiEncoders
    plugin in grandMA3"*, *"API port 47800 is not free: …"*.
  * errors (amber), *"Not sent to grandMA3: <reason>"*: something the agent could not post, e.g. *grandMA3 not
    ready*, *grandMA3 is busy*, *grandMA3 is holding hardware keys back*.

## grandMA3 page

*"OpenMidiEncoders works inside grandMA3 onPC on this computer and gives it real console input."*

### Choose grandMA3 card

* **Status line** with a light: *No grandMA3 selected*, *Connecting to PID n*, *grandMA3 is starting*,
  *Connected to grandMA3 2.5.1.1 (PID n)*, *This grandMA3 version is not supported (supported: 2.5.1.1)*,
  *grandMA3 has quit*, *grandMA3 is not running*, *Could not connect: …*, and on macOS *macOS does not let
  OpenMidiEncoders into this grandMA3…* or *grandMA3 is prepared. Restart it to connect.* **Disconnect** is shown only
  while there is a connection to let go of (connecting, starting, connected; not after grandMA3 quit): it unloads the
  agent, which releases held executor keys and clears touch frames.
* **Running grandMA3 instances**, refreshed every 2 seconds. Each row shows *grandMA3 onPC 2.5.1.1*, the show in
  quotes (from the window title) and the process ID, and on the right:
  * *Connected*, *Connecting…* or *grandMA3 is starting…* when it is the one OpenMidiEncoders works with,
  * *Version x is not supported* for other versions,
  * **Connect** otherwise,
  * on macOS, for a grandMA3 that has not been prepared: *Needs to be prepared once* and **Prepare…** (see
    [Installing on macOS](install-macos.md#prepare-grandma3-once)). Prepare explains what it does and asks first, then
    macOS asks for an administrator password. Afterwards it offers **Restart grandMA3**: OpenMidiEncoders quits
    grandMA3 the normal way (grandMA3 may ask about saving the show), starts it again and connects to it.
  * on macOS, for a grandMA3 that was prepared while it was running (it started before the new signature):
    *Prepared · restart grandMA3 to finish* and **Restart grandMA3**; *Restarting grandMA3…* while it restarts.
    Such a grandMA3 is never shown as connectable and is not connected to automatically.
* **Or enter a process ID** + **Connect**: for when the list cannot see grandMA3.
* **Connect automatically when grandMA3 starts (if only one is running)** (saved as `follow_restarts`):
  * with exactly one supported grandMA3 running and none chosen, OpenMidiEncoders connects by itself (unless you
    pressed Disconnect in this session);
  * when the connected grandMA3 quits or crashes and a new one starts (grandMA3's own `app_system` restarts it
    after a crash), it follows it to the new process.

### Plugin card

* **Status**: *The plugin is running (version 0.0.1)* (green); *grandMA3 runs an older plugin (x). Install, then
  import it again.* (amber); *The plugin is not running. Connect to grandMA3 first.* (grey, while not connected);
  *The plugin is not running* (amber). "Running" means a plugin report arrived in the last 3 seconds.
* What the plugin does: moves executor faders and reports the fader page and positions; keys, encoders and knobs
  work without it.
* **1. Install** copies the two plugin files into grandMA3's plugin library (Windows
  `C:\ProgramData\MALightingTechnology\gma3_library\datapools\plugins`, macOS
  `~/MALightingTechnology/gma3_library/datapools/plugins`) and creates the inbox folder. The button reads
  **Installed** (disabled) while the files there are byte-identical to the app's.
* **2.** the import command with **Copy**; **3.** the start command with **Copy**.
* When an older plugin runs: how to replace it (`Delete Plugin "OpenMidiEncoders"`, import, start).

## MIDI page

*"Choose the controllers OpenMidiEncoders listens to. What they do is set on the Mappings page."*

* **Controllers**: one checkbox per MIDI input port, refreshed every 2 seconds. A ticked port shows *Listening*
  (open), *Not connected* (unplugged; it reopens by itself when plugged in again) or the error (e.g. used by
  another program). A ticked port that is unplugged stays in the list. See [MIDI mappings](midi.md#ports).
* **Monitor**: the last 60 messages from the ticked controllers, newest first, with columns *Message* (e.g.
  `CC 16 · ch 1 · value 65`), *Mapped to* (the mappings that used it, or —) and *Controller*. **Pause** freezes
  it, **Clear** empties it. It repaints at most 10 times a second and only while visible.

## Mappings page

The list of [MIDI mappings](midi.md): *grandMA3* (the action), *MIDI* (`CC 16 · ch 1`), *Reads as*, *On* (a
checkbox that switches a mapping off without deleting it), and **Edit** / **Remove**. A row's MIDI column lights
up in the accent colour for a quarter second whenever its control is used.

**Add mapping** opens *Choose a grandMA3 control*: a searchable tree of every action (Keys, Encoders, Knobs,
Faders, Executor keys); you can also type any action id (e.g. `fader:115`, `knob:402`). **Next** opens *Learn
MIDI*:

* the prompt (*Press the button…*, *Turn the encoder or knob…*, *Move the fader…*) and *Waiting for MIDI…*;
* when no controller is ticked, *No MIDI controller is selected yet* with a link to the MIDI page;
* the first message heard fills in **Message** (Note / Control change (CC) / Pitch bend), **Number**,
  **Channel** (0 = any), **Reads as** (a best guess, see [MIDI mappings](midi.md#reads-as)), **Speed** (relative
  actions only) and **Controller** (the port, or *Any controller*). Using another control learns that one
  instead; the release of the button just learned is ignored;
* every field can also be set by hand;
* a hint when the same MIDI control is already mapped: *This control is also mapped to … Both will run.*

While the dialog is open, MIDI messages only go to it, not to grandMA3. **Save** stores the mapping.

## Apps page

*"Apps such as commandPad send their keys, encoders and faders to OpenMidiEncoders, which passes them on to
grandMA3. Apps never talk to grandMA3 themselves."*

### Address card

* *Enter this address in the app:* `ws://127.0.0.1:<port>/ws` with **Copy**.
* Below: *Only apps on this computer can connect*, or *From other computers: ws://192.168.1.20:47800/ws (Ethernet),
  …. Apps there can press keys and move faders in grandMA3*, or *Other computers are allowed, but none of the
  chosen networks is connected*.
* **Allow apps on other computers**; when ticked: **All networks, also ones connected later**, or untick it and
  tick single networks (each with its addresses, or *not connected*); refreshed every 3 seconds.
* **Port** (1024–65535, default 47800) and **Apply** (enabled when something changed). Apply restarts the API
  with the new port and networks; a port that is taken shows *API port n is not free: …*. See
  [Network access](network.md).

### Connected apps card

One row per connected app: its name, *this computer* or its address, and the network it came in on. Refreshed on
every change and every second.

## Activity page

*"What OpenMidiEncoders sent to grandMA3"*: every input from MIDI controllers, apps and the window.

* **Inputs**: the last 300, newest first, with *Time*, *Control* (e.g. *Store*, *Encoder 1 inner ring*, *Executor
  201 fader*), *What* (*press*, *release*, *turn +3*, *55.0 %*, *desk lock*) and *From* (*MIDI*, an app's name from its
  `hello`, or *app*). **Pause** stops adding lines, **Clear** empties both lists; the count of inputs since
  OpenMidiEncoders started is shown next to Pause.
* **Not sent**: the last 50 notices and errors with their time: input grandMA3 did not get and why (e.g. *grandMA3
  not ready*, *… need the plugin*).

It repaints at most 10 times a second and only while it is shown.

## Settings page

* **Window**: *Keep running in the notification area / menu bar when the window is closed* (`close_to_tray`).
  When off, closing the window quits. **Run the setup again** opens the first-start setup.
* **grandMA3 on this Mac** (macOS only): whether grandMA3 onPC is *Prepared for OpenMidiEncoders* or the
  *Original (MA Lighting's signature)*, with the grandMA3 app it means (the running one, else the installed 2.5.1.1).
  **Prepare…** prepares it; **Restore original…** gives grandMA3 back the original kept when it was prepared: it
  asks first, disconnects OpenMidiEncoders (and does not reconnect by itself), then macOS asks for an administrator
  password. If grandMA3 is running it offers **Restart grandMA3** / *Later*; until the restart the card and the
  grandMA3 page say *Original restored · restart grandMA3 to finish*. The password prompt and the restart run in
  the background, so the window stays responsive (*Preparing… / Restoring… / Restarting grandMA3…*).
* **About**: version, the supported grandMA3 version and the app API version (*OME API - V1*), and a **Support ilovecats4606 on Ko-Fi** link (https://ko-fi.com/ilovecats4606) with a tip that it can be left out
  by building with the no-Ko-fi flag (see [Development](development.md#building)).
  **GitHub** opens the project page; **Check for updates** asks GitHub's releases API for the latest release and says whether there is a newer one; *Check for updates when OpenMidiEncoders starts* (on by default) does that once, a few seconds after start, and speaks up only when there is a newer version. The update dialog says *A new version of OpenMidiEncoders is available* with **Skip this version** (no more reminders for that version), **Ask me next time** and **Download** (opens the release on GitHub). Nothing but the request for the latest release is sent to GitHub.

## First-start setup

Shown on the first start (until finished or skipped; `onboarding_done`) and by *Run the setup again*. Steps:
**Welcome** → **grandMA3** (the instance list without the auto-connect switch) → **Plugin** → **Controller** →
a summary (*You're ready* / *Almost there*, with the state of grandMA3, the plugin and MIDI, and the address for
commandPad). The breadcrumbs at the top show the step. **Next** reads *Skip this step* until the step is done
(connected / plugin running / a controller ticked). **Skip setup** ends it at any time.

## Tray / menu bar icon

* Click (Windows: click or double-click): open the window.
* Menu: **Open OpenMidiEncoders**, **Quit**. Quit stops everything: MIDI ports close, apps are disconnected
  (their held keys are released), the agent is unloaded.
* Tooltip: *OpenMidiEncoders* and the grandMA3 status.
* The first time the window is closed to the tray a message says it is still running.

## Single instance

Only one OpenMidiEncoders runs per user (a local socket named `OpenMidiEncoders-<user>`). Starting it again asks
the running one to show its window and exits.
