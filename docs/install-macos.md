# Installing OpenMidiEncoders on macOS

OpenMidiEncoders runs on the Mac that runs **grandMA3 onPC 2.5.1.1 for macOS**. The release is built for the
Mac it is built on: `OpenMidiEncoders-<version>-macos-arm64.dmg` is for Apple Silicon (M1 and later). The agent's
macOS profile is for the arm64 part of grandMA3; an Intel Mac would need an x86_64 build and its own profile
(see [The macOS port](macos-port.md#intel-macs)).

## Install

1. Open `OpenMidiEncoders-<version>-macos-arm64.dmg` and drag **OpenMidiEncoders** onto **Applications**.
2. The app is signed ad hoc (there is no Apple Developer ID signature), so on the first start macOS says it
   cannot check it. Either right-click (Control-click) the app in Applications → **Open** → **Open**, or open
   *System Settings → Privacy & Security* and click **Open Anyway** next to the message about OpenMidiEncoders.
   macOS remembers the choice.
3. macOS may ask whether OpenMidiEncoders may find devices on your local network: allow it if apps on other
   computers (commandPad on a tablet's computer, …) should reach it. Apps on the same Mac work without it.

OpenMidiEncoders is single-instance per user: opening it again only brings its window to the front.

## Prepare grandMA3 once

grandMA3 onPC for macOS is signed with Apple's *hardened runtime*. macOS then refuses every other program
access to grandMA3's memory, including programs of the same user, unless grandMA3 says it may be debugged. The
agent needs that access (it is the only way to give grandMA3 console input), so a fresh grandMA3 shows as
**Needs to be prepared once** on the grandMA3 page, and connecting to it ends with *"macOS does not let
OpenMidiEncoders into this grandMA3"*.

**Prepare…** fixes this:

* It signs grandMA3's program (`grandMA3 onPC 2.5.1.1.app/Contents/MacOS/app_gma3`) again, ad hoc, with
  grandMA3's own entitlements plus one more: `com.apple.security.get-task-allow` ("may be debugged"). The code,
  the hardened runtime and all other entitlements stay as they are.
* Because the app is in /Applications, macOS asks for an administrator's name and password.
* Before the first change the original `app_gma3` (with MA's signature) is copied to
  `~/Library/Application Support/OpenMidiEncoders/originals/2.5.1.1/app_gma3`.
* The new signature counts from grandMA3's next start, so OpenMidiEncoders then offers **Restart grandMA3**: it
  quits grandMA3 the normal way (grandMA3 may ask about saving the show), starts it again and connects to it
  (automatically when *Connect automatically* is on and only one grandMA3 runs). Choose *Later* to restart it yourself;
  until then the row says *Prepared · restart grandMA3 to finish*.

Installing or updating grandMA3 brings back MA's original signature; prepare it again then. To undo it without
reinstalling, use **Restore original…** under *grandMA3 on this Mac* on the Settings page (it asks for an
administrator password and offers to restart grandMA3), or copy the kept original back yourself:

```
sudo cp -p ~/Library/Application\ Support/OpenMidiEncoders/originals/2.5.1.1/app_gma3 \
  "/Applications/grandMA3 onPC 2.5.1.1.app/Contents/MacOS/app_gma3"
```

What it does to grandMA3 is described in [The macOS port](macos-port.md#why-grandma3-has-to-be-prepared).

## First start

The same short setup as on Windows (see [The window](window.md#first-start-setup)): connect to grandMA3, add the
plugin, choose MIDI controllers. On macOS:

* *Install* copies the plugin into grandMA3's user library, `~/MALightingTechnology/gma3_library/datapools/plugins`.
  Then type the same two grandMA3 commands as on Windows:

  ```
  Import Plugin Library "OpenMidiEncoders.xml" At Plugin "OpenMidiEncoders"
  Plugin "OpenMidiEncoders"
  ```

* The plugin's inbox and report are in `~/MALightingTechnology/gma3_library/OpenMidiEncoders/`.
* The show name next to a running grandMA3 comes from its window title. macOS only shares other apps' window
  titles with apps that have the *Screen Recording* permission; without it the grandMA3 page shows the version
  (from the app bundle) and the process ID only. Nothing else depends on it.

## Where things are on macOS

| What | Where |
|---|---|
| The app | `/Applications/OpenMidiEncoders.app` |
| Settings and mappings | `~/Library/Application Support/OpenMidiEncoders/settings.json` |
| Kept original of grandMA3's program | `~/Library/Application Support/OpenMidiEncoders/originals/<version>/app_gma3` |
| Plugin files | `~/MALightingTechnology/gma3_library/datapools/plugins/OpenMidiEncoders.{xml,lua}` |
| Plugin inbox / report | `~/MALightingTechnology/gma3_library/OpenMidiEncoders/inbox.txt`, `report.txt` |
| The icon while the window is closed | the menu bar (top right) |

## Starting with the Mac

The macOS release has no installer option for this. Add OpenMidiEncoders in *System Settings → General → Login
Items → Open at Login*. To start it in the menu bar without the window, run it with `--minimized`, for example
from a login script: `open -a OpenMidiEncoders --args --minimized`.

## Uninstalling

To uninstall, quit and move to Bin.