# Installing OpenMidiEncoders on Windows

OpenMidiEncoders runs on the computer that runs grandMA3 onPC **2.5.1.1**, Windows 10 or 11 (x64). Its agent
works inside grandMA3's own process (`app_gma3.exe`), so it cannot run on another computer. Apps such as
commandPad can be anywhere on the network (see [Network access](network.md)).

## Install

1. Run `OpenMidiEncoders-<version>-setup.exe`. No administrator rights are needed: by default it installs
   for the signed-in user (`%LOCALAPPDATA%\Programs\OpenMidiEncoders`); the setup offers an all-users
   install (`C:\Program Files\OpenMidiEncoders`), which asks for administrator rights.
2. Optional tasks in the setup:
   * **Create a desktop shortcut.**
   * **Start OpenMidiEncoders in the notification area when I sign in.** Adds
     `"…\OpenMidiEncoders.exe" --minimized` to `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`
     (removed again by the uninstaller). With `--minimized` the window does not open; the icon appears in the
     notification area.
3. The setup closes a running OpenMidiEncoders before it replaces files (`CloseApplications=yes`) and offers
   to start it at the end.

OpenMidiEncoders is single-instance per Windows user: starting it again only brings the running window to the
front.

## First start

On the very first start the window opens together with a short setup (see [The window](window.md#first-start-setup)):

1. **Connect to grandMA3.** Running grandMA3 instances are listed with their show and process ID. Pick one,
   or type a process ID. You can skip this.
2. **Add the plugin.** *Install* copies `OpenMidiEncoders.xml` and `OpenMidiEncoders.lua` into
   `C:\ProgramData\MALightingTechnology\gma3_library\datapools\plugins`, then you type two commands in
   grandMA3 (both have Copy buttons):

   ```
   Import Plugin Library "OpenMidiEncoders.xml" At Plugin "OpenMidiEncoders"
   Plugin "OpenMidiEncoders"
   ```

   The import is needed once per show file; the second command starts the plugin and is needed after every
   show load and every grandMA3 start. Keys, encoders and knobs work without the plugin; faders, the desk lock
   and the fader positions in apps need it. See [The plugin](plugin.md).
3. **Choose your MIDI controller.** Tick the MIDI inputs to listen to. commandPad needs no MIDI controller.

Then map controls on the **Mappings** page ([MIDI mappings](midi.md)).

## Updating

Run the new setup over the old one: settings and mappings are kept (they are in
`%APPDATA%\OpenMidiEncoders\settings.json`, not in the program folder). When the plugin changed, the grandMA3
page says that the show runs an older plugin; install it again and re-import it into the show:

```
Delete Plugin "OpenMidiEncoders"
Import Plugin Library "OpenMidiEncoders.xml" At Plugin "OpenMidiEncoders"
Plugin "OpenMidiEncoders"
```