# The agent

The agent (`src/openmidiencoders/ma/agent.js`) is a [Frida](https://frida.re) script that OpenMidiEncoders loads into grandMA3's own process (`app_gma3.exe` on Windows, `app_gma3` on macOS) when it connects. It is the only way to give grandMA3 real hardware input: grandMA3 onPC has no API for console keys, encoders or executor buttons.

## Rules it keeps

* **No hooks, no patched code.** It never changes or intercepts grandMA3's code or the system's (no Frida
  `Interceptor`). A hook is code Frida has to patch in and take out again, and taking hooks out while grandMA3's
  threads run through them is where Frida itself can fail and take grandMA3 down.
* **Only what a console does.** It posts the same input objects a console's drivers post, into the same queue, and
  calls grandMA3's own functions for what the console's driver path does (the executor button step, the LED
  colour code).
* **Everything checked first.** Every address comes from a *profile* for one exact grandMA3 build, and the profile
  is only used when code signatures and vtables in the running grandMA3 match. Objects are checked by their vtable
  (or RTTI class name) before they are used, on the thread that uses them.
* **Work on grandMA3's UI thread runs as grandMA3's own work.** Code that touches grandMA3's objects (touch frame,
  LED colours, executor buttons, hidden encoder bar) runs as the `Execute` of an input entry that grandMA3's Pult
  thread takes from its queue, never on Frida's thread.
* **Nothing is left behind.** That code lives in memory that is never freed (grandMA3 may still hold an entry
  after the agent is unloaded, e.g. a calculator keeps the key event that opened it). On unload the agent clears
  its touch frames and releases held executor buttons.
* **Frida's own leftovers are removed (macOS).** Frida's agent redirects two system functions (libunwind, libdyld)
  and does not take the redirects out when it unloads, which would crash grandMA3 at its next C++ exception. The
  one code write the agent does is putting the original bytes back over exactly those redirects, right after it is
  loaded ([details](macos-port.md#fridas-leftover-redirects-fixed)). It changes nothing else.

## RPC interface

The injector calls these (`script.exports_sync`):

| Call | Returns |
|---|---|
| `status()` | `{compatible, version, why, ready, executor, touch, execKeys, platform, barShown, stats: {posted, dropped, lastError}}` |
| `events(list)` | `'ok'` or the first error; `list` items: `['k', code, state]` key, `['t', type, clicks, resolution, pressed, executor, special]` turn, `['f', bit, on]` touch frame, `['x', code, state, executor]` executor button |
| `keyStates()` | `{pressed: [key codes held], active: [LED tokens on]}` or `null` |
| `encoderLeds()` | 10 colours `0xRRGGBB` (inner1, outer1, … outer5; 0 = off) or `null`; also asks a hidden bar to refresh |
| `executorColors(items)` | per item `null` (no executor), `0` (no object), `-1` (own LED logic), or `0xRRGGBB`; items `{path: [1-based child indices from Root], kind: 'exec'|'special'}` |
| `restoreCode(items)` | macOS: `items` `[{address, original}]` from `macos.leftover_redirects(pid)`; writes `original` (16 bytes) back where the code starts with a Frida redirect; returns the addresses restored. The injector calls it right after loading the agent |
| `dispose()` | called by Frida on unload: clears touch frames, releases held executor buttons |

`status.compatible` false → the injector reports *not supported*; `ready` false (no live Pult yet) → *grandMA3 is
starting*; `execKeys` tells the engine whether executor buttons are available.

Key states: 1 press, 0 release, 3 double press, 4 release after the encoder turned while held.

## Hardware input

A console's drivers feed grandMA3 through the **Pult** (`Gma3UI::Gma3Pult`, found through a global pointer and
checked by its vtable): they allocate an input entry, fill it, run its *prepare* step, push it into the Pult's
locked hardware queue and wake the Pult thread, which later calls the entry's `Execute`.

* **Keys** — `DB::HWKeyEntry`: the `VirtualKey` object for the key code (from Root's key table, checked: its code
  must match), the state, "no physical button" (index −1, special −1, station display 1).
* **Turns** — `DB::HWEncoderEntry`: encoder type (`Enums.EncoderType`), detents, detents per turn, *pressed*; an
  executor knob (type 16) names its executor (`executor − 101`) or special executor (`n − 1`), which grandMA3
  resolves in the entry's `Execute`.

Entries are allocated with grandMA3's own allocator (its pools), so grandMA3 frees them normally.

## Executor buttons

A console executor button press is a `DB::HWKeyEntry` with key `EXEC` (or an X key's code) naming its executor
that first goes through grandMA3's **hardware key step**. The step resolves the executor, asks it whether the key
is a playback key in the current context, records the decision in the button's record (2 = playback, 1 = command
line; cleared on release) and then queues the entry itself. Posting a plain entry would skip the step (that only
gives command-line targeting).

The agent calls the step on grandMA3's UI thread (`cp_hwkey`), with Root, the Pult and the command line
(`DB::BigCmdline`) exactly as grandMA3's own key input does:

* one **button record** per (key code, executor), in agent memory that is never freed, like grandMA3's physical
  button records (record `+0xd0` key code, `+0xd8` button index, `+0xdc` special −1, `+0xe8` the step's decision);
* a ring of **16 carrier entries**; a carrier is reused only after its last press ran (otherwise *grandMA3 is
  busy*);
* before calling: Root, Pult and BigCmdline are checked by vtable, the entry/template by its pointer, and grandMA3
  must not be holding hardware keys back (Windows: grandMA3's hold flag; macOS: no dialog has captured the keys).
  A failed check drops the press and records why (`j[11]`).

The two builds differ: on Windows the step takes a ready entry (`Step(Root, entry, Pult, BigCmdline)`), on macOS it
builds the entry itself from a 0x28-byte button template (`Step(Root, template, Pult, BigCmdline, station)`;
template: record, VirtualKey, station, state, time). On macOS the record's button index is `executor − 101` (the
step takes the executor from it).

## Touch frame

grandMA3 keeps one "touched" bit per executor fader in `DB::ExecutorKeyStatus` (a global object; a console sets it
from its fader's touch sensor), and its executor display draws a white frame around a touched executor. Bits:
`executor − 101` for executors 101–490, `390 + n − 1` for special executor n; 433 bits.

`cp_touch` runs on the UI thread and writes only those bits, only into the live ExecutorKeyStatus (vtable
checked), from a per-bit "touched" / "to clear" table. It is idempotent. Bits the agent set are cleared on unload.

## LED colours

`cp_colors` runs on the UI thread. For each item it walks Root's object tree by child indices (the plugin reports
the page's and the special executors' paths), checks the executor by its vtable, asks it for its **playback
object** (an Exec virtual function) and, if that object uses grandMA3's **default LED colour function**, calls it
with a console LED context (RGB LED, off colour ABGR `0xff000000`). Objects with their own LED colour function
(e.g. MasterGrand) need a console context and are reported as `-1` ("unknown"). Results are ABGR, converted to
RGB.

**Encoder LEDs** are read directly: BigCmdline keeps the 10 dual encoder LED colours a console's Pult tick sets.

## Key LEDs

BigCmdline's key handler keeps two bit sets: key codes held down (from any source, grandMA3's keyboard included)
and LED tokens that are on (grandMA3 sets and flashes them). `keyStates` returns both; `keylights.py` turns them
into backlights.

## Hidden encoder bar

grandMA3 delivers dual encoder events only to an encoder bar receiver whose whole parent chain is visible (its
`IsVisible` with "ask the parent"). When none is visible, encoder turns and encoder keys go through `cp_exec`:

* for every receiver in the Pult's registry that is visible itself, set bit 35 of its flags ("don't ask the
  parent"), call grandMA3's own dispatcher for the entry, then clear the bit again;
* for a key entry (Windows only), first run grandMA3's grid rebuild of the bar's preset encoder controls (it is
  stale after a show load with the bar hidden). The macOS profile has no address for that rebuild, so on macOS an
  encoder key with the bar hidden goes straight to the dispatcher (verified: it opens the calculator); only a show
  loaded while the bar is hidden may need the bar shown once before encoder keys act on the new show's encoders;
* a "refresh" entry (no event) calls the bar's refresh function, so a hidden bar's targets and LED colours follow
  (sent after every `encoderLeds` read).

While a bar is visible, encoder entries are posted plainly.

## Profiles

Everything that depends on the grandMA3 build is in `PROFILES`. A profile is used only if its code signatures match
the running grandMA3 and its vtables point at the expected functions; otherwise the agent reports
`unsupported grandMA3 build: <why>` and does nothing. The touch frame and executor buttons have their own
signature sets: if only those do not match, the rest still works (`touch` / `execKeys` false).

| | Windows x64 (`2.5.1.1`) | macOS arm64 (`2.5.1.1-mac-arm64`) |
|---|---|---|
| Module | `app_gma3.exe` | `app_gma3` (arm64 slice), addresses relative to 0x100000000 |
| C++ ABI | MSVC: one destructor slot, RTTI locator at vt[-1] | Itanium: two destructor slots, offset-to-top / typeinfo at vt[-2] / vt[-1] |
| `Execute` slot | 1 | 2 |
| Entry allocation | per-class allocators (`0x1f8210` key, `0x1f8540` encoder) | pool `Alloc(pool)` `0x17b5808` with pools `0x278f308` (key, 0xa0 bytes), `0x278ede0` (encoder, 0x98 bytes) |
| Posting | `entry->vf[3]` (prepare), locked push `0x127440` into Pult+0x3c0, `ReleaseSemaphore(Pult+0x428)` | `Post(Pult+0x518, entry)` `0x1808428`: prepare, locked push, wake (condition variable) |
| HWEncoderEntry fields | type +0x90, clicks +0x94, resolution +0x98, pressed +0x9c (u32) | type +0x89, clicks +0x8c, resolution +0x90, pressed +0x94 (u16) — Itanium reuses the base's tail padding |
| HWKeyEntry fields | VirtualKey +0x30, state +0x40, button record +0x28, executor +0x60 | the same |
| Pult global / vtable | `0x2f20da8` / `0x21ca9d0` | `0x2b73a28` / `0x2461478` |
| Root global, key table | `0x2ee5920`, Root+0x1f8 → +0xa30 + code·8 | `0x64bd830`, Root+0x330 → +0xa30 + code·8 |
| BigCmdline | `[Pult+0x190] − 0x78` | `[Pult+0x270] − 0x78` |
| Key handler bit sets | BigCmdline+0x3f8: pressed +0xd0, active +0x100 | the same |
| Encoder LED colours | BigCmdline+0x1f8 | BigCmdline+0x1f8 |
| Encoder bar registry | Pult+0x75d0, list +0x150, flags +0x198, IsVisible slot 0xe40, refresh slot 0x1310 | Pult+0x7738, list +0x150, flags +0x198, IsVisible 0xe90, refresh 0x1370 |
| Pult dispatchers | encoder 0xe80, key 0xf78 | encoder 0xed0, key 0x1020 |
| Grid rebuild for hidden-bar encoder keys | `0x4f97b0` | not used |
| Exec playback object slot / function | 0xae0 / `0x18b3280` | 0xb30 / `0x19ff024` |
| LED colour slot / default function | 0xee0 / `0x26aec0` | 0xf30 / `0xd0f8d4` |
| Exec / SpecialExecutor vtables | `0x1d2d368` / `0x1be56a0` | `0x2045138` / `0x1f8c748` |
| ExecutorKeyStatus global / vtable / touch bits | `0x2f17e60` / `0x1bde400` / +0x108 | `0x64f4f08` / `0x2251808` / +0x108 |
| Hardware key step | `0x187d930(Root, entry, Pult, Big)` | `0x1a7bfe0(Root, template, Pult, Big, station)` |
| "Hold keys" check | byte `0x28d66ff` | Root+0x2e20 (a key capture hook) must be null |
| Executable memory | one `VirtualAlloc` RWX block (code + data) | code in a `MAP_JIT` mapping (written with `pthread_jit_write_protect_np`), data in a separate RW mapping |

The code that runs on grandMA3's UI thread (`cp_exec`, `cp_colors`, `cp_touch`, `cp_hwkey`) is C compiled by
Frida's CModule (TinyCC) for the running CPU, then checked to be position independent (no RIP-relative operands
on x64; no `adr`/`adrp`/literal loads on arm64; no branch out of the block) and copied into the never-freed
memory. Its context words sit in front of a copied entry vtable, below the vtable's header (`SHIFT` = 0 on
Windows, 1 on macOS, so offset-to-top and typeinfo stay intact for anything grandMA3 does with the vtable).

How the macOS addresses were found is in [The macOS port](macos-port.md).

## Dev tools

* `dev/agent_call.py '<events json>' [wait] …` loads the agent on its own and posts events. Not while
  OpenMidiEncoders runs: two Frida sessions ending at the same moment can crash grandMA3.
* `dev/frida_run.py <script.js> [seconds]` loads any Frida script and prints what it sends.

Both find grandMA3 with `instances.find` (Windows and macOS) and, on macOS, remove Frida's leftover redirects right
after attaching (`macos.remove_redirects`). Any other Frida tool used on grandMA3 for macOS (frida-trace, the REPL)
leaves them behind; run OpenMidiEncoders (or one of these tools) against that grandMA3 afterwards, or restart
grandMA3, before it throws its next C++ exception.
