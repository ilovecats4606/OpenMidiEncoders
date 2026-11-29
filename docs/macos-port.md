# The macOS port

OpenMidiEncoders runs on macOS with the same features as on Windows. This page explains what is different inside,
how the macOS agent profile was found, and what was verified on a real Mac.

## What differs from Windows

| Area | Windows | macOS |
|---|---|---|
| grandMA3 process | `app_gma3.exe` | `app_gma3` in `grandMA3 onPC 2.5.1.1.app/Contents/MacOS` (universal binary; the arm64 slice runs on Apple Silicon) |
| Finding it | Frida's process list, window titles via `EnumWindows` | `libproc` (`proc_listallpids`, `proc_pidpath`), version from the bundle's `Info.plist`, window titles via CoreGraphics (needs Screen Recording permission; optional) |
| Attaching | works for the signed-in user | grandMA3's hardened runtime refuses it until grandMA3 is **prepared** (below) |
| Agent profile | `2.5.1.1` (MSVC x64) | `2.5.1.1-mac-arm64` (Itanium arm64), see [The agent](agent.md#profiles) |
| Agent memory | `VirtualAlloc` RWX | `mmap` with `MAP_JIT` for code, a separate RW mapping for data |
| Plugin library | `C:\ProgramData\MALightingTechnology\gma3_library` | `~/MALightingTechnology/gma3_library` |
| Settings | `%APPDATA%\OpenMidiEncoders` | `~/Library/Application Support/OpenMidiEncoders` |
| Network adapters | `GetAdaptersAddresses` | `getifaddrs` + `networksetup -listallhardwareports` |
| MIDI | Windows MultiMedia (numbered port names) | CoreMIDI |
| Window font | Segoe UI 10 pt | the system font, 13 pt |
| Without a window | notification area | menu bar |
| Package | Inno Setup installer | `.app` in a `.dmg`, signed ad hoc |

The Lua plugin, the engine, the API, MIDI mappings and the window are the same code.

## Why grandMA3 has to be prepared

`app_gma3` is signed by MA Lighting with the hardened runtime (`flags=0x10000(runtime)`) and these entitlements:
`allow-jit`, `allow-unsigned-executable-memory`, `disable-executable-page-protection`, `disable-library-validation`,
`device.audio-input`, `device.microphone`. It does not have `com.apple.security.get-task-allow`. macOS therefore
refuses `task_for_pid` on it to every non-root program that is not Apple's debugger, and Frida reports *unable to
access process … from the current user account*.

Preparing re-signs `app_gma3` ad hoc with the same entitlements plus `get-task-allow`. Frida can then attach as the
signed-in user (with Developer Tools access, which macOS grants to admin users). Nothing in grandMA3's code changes.

* The re-signed binary breaks the seal of MA's outer app signature. On the test Mac grandMA3 starts and runs normally
  that way (Gatekeeper checks the seal only for quarantined downloads).
* Running OpenMidiEncoders as root would also work on a Mac with System Integrity Protection disabled, but is not
  supported: the app is a normal user app.

### A prepared copy for development

Instead of preparing the installed grandMA3, a copy can be prepared (no administrator rights needed):

```
ditto "/Applications/grandMA3 onPC 2.5.1.1.app" ~/ma-dev/"grandMA3 onPC 2.5.1.1.app"
codesign -d --entitlements :- "/Applications/grandMA3 onPC 2.5.1.1.app/Contents/MacOS/app_gma3" > ent.plist
/usr/libexec/PlistBuddy -c "Add :com.apple.security.get-task-allow bool true" ent.plist
codesign -f -s - --options runtime --entitlements ent.plist ~/ma-dev/"grandMA3 onPC 2.5.1.1.app/Contents/MacOS/app_gma3"
open ~/ma-dev/"grandMA3 onPC 2.5.1.1.app"
```

Quit the installed grandMA3 first (only one may run).

## How the macOS profile was found

grandMA3 for macOS is built from the same source with clang, so its objects and functions are the same as on
Windows, but every address differs and the binary has no symbols for MA's own code. It does keep C++ RTTI
(typeinfo names such as `N2DB10HWKeyEntryE`). The steps:

1. **Vtables from RTTI.** Find the typeinfo name string, the typeinfo object that points at it, and the vtables that
   point at the typeinfo (offset-to-top 0 = the primary vtable): `HWKeyEntry`, `HWEncoderEntry`, `Gma3Pult`, `Root`,
   `BigCmdline`, `ExecutorKeyStatus`, `Exec`, `SpecialExecutor`.
2. **Execute and prepare.** Compare the entry vtables with Windows: Itanium's two destructor slots move `Execute` to
   slot 2 and *prepare* to slot 4. The Mac `HWKeyEntry::Execute` is instruction for instruction the Windows one; its
   dispatcher call reveals the Pult's key dispatcher slot (0x1020 vs 0xf78).
3. **Allocation and posting.** The functions that store the `HWKeyEntry` vtable are its constructors; one of them is
   grandMA3's physical button handler, which allocates from a pool (`Alloc(pool)`) and tail-calls `Post(queue,
   entry)`, which runs *prepare*, locks the queue, links the entry and signals a condition variable. The encoder
   pool came from the one encoder construction site that allocates.
4. **Globals.** A live scan of grandMA3's data for pointers to objects with the Pult, Root and ExecutorKeyStatus
   vtables, cross-checked by code references (the Pult pointer used by 136 functions, Root by 1147).
5. **Encrypted code.** Parts of grandMA3's code (`__ctext` on macOS, `.ctext` on Windows) are encrypted in the file
   and decrypted at start. The decrypted section was dumped from the running process and analysed like the rest.
6. **The key step.** The Windows notes name its callee `0x308e50` (resolve the executor of a key entry). Its Mac twin
   (`0x837630`, identical code) has one caller in `__ctext`: the Mac key step (`0x1a7bfe0`), which on macOS builds
   the key entry itself from a button template. Its caller (the hardware key input) shows the arguments: Root, the
   template, the Pult, BigCmdline, the station index, and Root+0x2e20, a key capture hook that takes keys instead
   while set.
7. **Data layouts.** Most object layouts are identical (VirtualKey, HWKeyEntry, BigCmdline's key handler and encoder
   LEDs, ExecutorKeyStatus). Objects that hold a `std::mutex` are larger on macOS (64-byte `pthread_mutex_t`), which
   moves Pult fields (command line +0x270, queue +0x518, encoder bar registry +0x7738). `HWEncoderEntry`'s own fields
   sit in the base class's tail padding (Itanium), so type / clicks / resolution / pressed are at
   +0x89 / +0x8c / +0x90 / +0x94.
8. **Virtual function offsets** of the larger classes are higher on macOS, by an amount that grows along the vtable
   (Itanium's second destructor slot and different overload ordering in every base class): +0x50 for the playback
   object (0xb30), the LED colour (0xf30), IsVisible (0xe90) and the encoder dispatcher (0xed0); +0x60 for the
   encoder bar's refresh (0x1370); +0xa8 for the key dispatcher (0x1020). **None was taken from the pattern alone**:
   each slot was confirmed by matching the function there with the Windows one (same field offsets, same callees),
   e.g. the default LED colour function is the one shared by exactly 1612 vtables on both builds, and the bar
   refresh sits between a getter and a no-op `ret` on both (an early guess of 0x1360 from the +0x50 pattern was
   wrong and was caught that way).
9. **Checks.** Every function the agent calls has a 24-byte code signature in the profile; vtable slots are checked
   at load.

## Verified on a Mac

Test machine: MacBook Air (Apple Silicon, arm64), macOS 27.0, grandMA3 onPC 2.5.1.1 for macOS (a prepared copy),
Python 3.13, Frida 17.15.4.

| Check | Result |
|---|---|
| Unit tests (OpenMidiEncoders 123, commandPad 43) | pass on macOS and Windows |
| Finding grandMA3 (pid, version, show from the title, prepared or not) | works |
| Network adapters (Wi-Fi, USB LAN) | found with their macOS names |
| Plugin | installs into `~/MALightingTechnology/gma3_library` (grandMA3's `GetPath(Enums.PathType.Library)`), runs, reports, moves faders |
| Frida attach to the stock grandMA3 | refused by macOS (hardened runtime), as expected |
| Frida attach to the prepared grandMA3 | works as the normal user |
| Agent profile | `compatible`, `ready`, executor code (CModule copied to MAP_JIT, position independent), touch frame and executor buttons available |
| **`tests/live/live.py` (commandPad → OpenMidiEncoders → grandMA3), from source** | **33/33** |
| **The same against the packaged `OpenMidiEncoders.app` and `commandPad.app`** | **33/33** |
| Hidden encoder bar (bar container hidden from Lua): 5 detents on encoder 1, the encoder key, 8 s of bar refreshes | dimmer 50 → 55, calculator opens, grandMA3 fine |
| Executor key functions | Go+ starts the sequence; Temp runs while held and stops on release |
| MIDI (a virtual CoreMIDI port, note 60 → Group), the port removed and created again three times | every note arrives (after the MIDI thread fix below) |
| Frida sessions: 10 in a row, 4 of them ended by killing the controller with `-9`, then stopping OpenMidiEncoders after a long active session | grandMA3 fine, no Frida code left in its system libraries |
| `.app` / `.dmg` builds | both apps build on the Mac (`installer/macos/build.sh`) |
| Windows, the same refactored agent (`tests/live/live.py` on Windows grandMA3 2.5.1.1) | 33/33; grandMA3 fine after the session ended; later 35/35 with the checks for Fix and the encoder bar |

The live check covers: the link and plugin (delete, import, start), command keys, the MA key fix, Clear, dual
encoder inner / outer, the inner knob's tap and press-and-turn, the round encoder key, the level wheel, executor fader
201 and master fader 1, the touch frame, motor faders, executor and encoder LED colours, the Grand knob, executor
knob 301, MA + X1 = Clone, X keys as executors with their colours, executor keys alone and in Copy / Move / Delete,
Store on an empty executor, Menu twice (save), the desk lock on and off, backlights (modes, flashing, MA keys) and
every key of the pad. Two of its checks assume show state (executor 201's key is Go+, a sequence is selected for
master fader 1); the check now sets both itself.

grandMA3 does not process hardware input while a modal dialog (e.g. its release notes / software agreement screen)
is open: entries wait in the queue and run when it closes.

## Frida's leftover redirects (fixed)

Frida's agent on macOS installs an *unwind sitter*: it redirects libunwind's
`UnwindCursor<…>::setInfoBasedOnIPRegister` and libdyld's `_dyld_find_unwind_sections` into its own code, so C++
exceptions can be unwound through code Frida generates. With Frida 17.15.4 on macOS 27 these two redirects are
**not taken out when the agent unloads** — after a clean detach as well as after the controller is killed. They then
point into the unloaded agent, and grandMA3's next C++ exception (it throws them in normal operation, e.g. on a UI
click) jumps into freed memory: grandMA3 crashes (its crash handler then hangs in the unwinder). This happened twice
during development before it was understood.

The fix (`ma/macos.py` + the agent's `restoreCode`): right after the agent is loaded, OpenMidiEncoders compares the
`__TEXT` of libunwind and libdyld in grandMA3 with its own copy (system libraries sit in the shared cache at the same
address in every process) and finds Frida's redirects (`ldr x16|x17, #lit; br` or `adrp x16|x17, page; br`). The
agent writes the original 16 bytes back with `Memory.patchCode`, only where it finds exactly such a redirect. From
then on nothing in grandMA3 depends on the agent's code, however the session ends. A redirect left by an older
session (from before the fix, or from another Frida tool) is removed the same way. The dev tools `dev/frida_run.py`
and `dev/agent_call.py` do the same through `macos.remove_redirects`.

Frida's other hooks while attached (`signal`, `exit`, `abort`, `__exit`, `thread_suspend`, `__platform_sigaction`)
are taken out correctly on every detach (checked by comparing the system libraries afterwards).

## MIDI on macOS (fixed)

CoreMIDI keeps its list of sources current only for the thread that made the process's first MIDI call. OpenMidiEncoders
first listed ports on the main thread and later from its ticker thread, so a controller plugged in after the start never
appeared. All MIDI port calls (listing, opening, closing) now run on one MIDI thread on macOS (`midi/ports.py`,
`midi_call`).

## Intel Macs

The profile is for the arm64 slice. On an Intel Mac grandMA3 runs its x86_64 slice, which needs its own profile
(found the same way); until then OpenMidiEncoders reports *This grandMA3 version is not supported* there, and the
`.app` would have to be built on an Intel Mac (or as universal2 with a universal Python).
