# The plugin

`OpenMidiEncoders.lua` (with `OpenMidiEncoders.xml`) is a grandMA3 Lua plugin that does what has no hardware
event: executor and master faders, the desk lock, and the fader page and positions for the apps. It is the same
file on Windows and macOS. Version 0.0.1, for grandMA3 2.5.1.1.

## Installing and starting

1. OpenMidiEncoders' *Install* button copies both files into grandMA3's user plugin library
   (`<library>/datapools/plugins`) and creates `<library>/OpenMidiEncoders/`:

   | OS | `<library>` |
   |---|---|
   | Windows | `C:\ProgramData\MALightingTechnology\gma3_library` |
   | macOS | `~/MALightingTechnology/gma3_library` |

2. In grandMA3, once per show file: `Import Plugin Library "OpenMidiEncoders.xml" At Plugin "OpenMidiEncoders"`
   (into the first free plugin slot named OpenMidiEncoders).
3. After every show load and every grandMA3 start: `Plugin "OpenMidiEncoders"` (or tap the plugin in the Plugins
   pool). It prints `[OpenMidiEncoders] plugin v0.0.1 running` in the command line feedback.

Arguments: `Plugin "OpenMidiEncoders" "status"` prints *OpenMidiEncoders plugin v0.0.1 running - app connected*
(or *stopped* / *not connected (start the OpenMidiEncoders app)*); `"stop"` stops it; `"start"` / `"restart"`
starts it again. Without an argument it starts unless this copy already runs, then prints the status.

## How it runs

A grandMA3 `Timer` calls its tick every **30 ms**. State shared by every copy of the plugin grandMA3 has loaded
is kept in `_G.OpenMidiEncoders`; it outlives a deleted plugin, so whether the plugin runs is told by its loop
ticking (`tickTime` newer than 0.5 s), never by a flag alone. Each start increments a generation number; a loop
of an older generation stops at its next tick, so a newly imported copy always takes over, also while the old
one is still running.

## Inbox

OpenMidiEncoders appends lines to `<library>/OpenMidiEncoders/inbox.txt`. Every tick the plugin renames it to
`inbox.work` (if the rename fails, the app is writing: next tick), reads and deletes it, and handles each line:

| Line | Does |
|---|---|
| `f <executor> <0..100>` | `GetExecutor(n):SetFader{value}` — the executor's fader on the current page (e.g. `f 201 55.50`) |
| `sf <n> <0..100>` | `SetFader` of `SpecialExecutor n` (1, 2 = master faders XFade1 / XFade2) |
| `press <executor>` / `unpress <executor>` | `Press` / `Unpress Executor <n>` — only for an executor with something assigned (fallback for executor keys without the agent's executor buttons) |
| `lock` | presses and releases the computer keyboard's **Pause** key (`Keyboard(1, 'press', 'Pause')`), which toggles the desk lock |
| `fg <n>` | selects feature group n in the encoder bar (`FeatureGroup <n>`, as tapping grandMA3's tab) |
| `ep <bank> <page>` | shows encoder page `<page>` of encoder bank `<bank>` (`Select EncoderBank <bank>.<page>`, as grandMA3's page cell "Gobo 1 of 2" does) |
| `lg <0\|1\|2>` | selects the layer group: 0 Values and Timings, 1 Phaser Overall, 2 Phaser Steps (the user profile's `ProgrammingLayerGroup`) |
| `ly <Layer>` | selects a layer (`ProgrammingLayer`): Absolute, Relative, Fade, Delay, Speed, SpeedMaster, Phase, Measure, NShot, Accel, Decel, Transition, Width; other words are ignored |
| `ping` | nothing; the app runs |

Values are clamped to 0…100. A line that fails prints `[OpenMidiEncoders] <line>: <error>` and the rest go on.

OpenMidiEncoders' side (`FaderWriter`): every 20 ms it writes one line per fader that changed (only the newest
value) plus pending commands. If the inbox cannot be written (the plugin was renaming it), everything is kept for
the next try, newer values winning. While the inbox is empty a `ping` is written every second — only into an
empty inbox, so a plugin that does not run gets one ping, not a growing file.

## Report

While the app runs (something arrived in the inbox in the last **3 s**), the plugin writes one line to
`<library>/OpenMidiEncoders/report.txt` when something changed, and at least once a second:

```
s;v=0.0.1;pg=14.14.1.13.1;se=14.19.1.7.1;f=552,-,0,1000,-,-,-,-,-,-;m=1:1000,2:0,5:1000;c=Store;n=4711
```

| Field | Meaning |
|---|---|
| `v` | plugin version |
| `pg` | the current executor page as 1-based child indices from `Root()` (the agent walks this path for LED colours) |
| `se` | the special executors' parent, as such a path |
| `f` | executor faders 201–210 in ‰ (0–1000); `-` = no executor or no fader level (nothing assigned) |
| `m` | special executors 1, 2 (master faders) and 5 (Grand master) as `n:‰` |
| `c` | what waits on the command line: its first word (`Store`), `?` for other text, empty when empty |
| `fx` | executors whose fader or X key shows another page's executor (**Fix**), as `201>14.14.1.13.6.101,…` (the path of the executor really there, from `GetExecutor`); only those that are not the current page's own (201–210, 291–298, 191–198) |
| `fg` | the encoder bar's feature group tabs: the feature groups the patch uses, as `1:Dimmer/2:Position/…` (a group is used when some subfixture has a UI channel for one of its attributes; recomputed when the patch changes, at most every 5 s) |
| `fa` | the active feature group's number (of `GetSelectedAttribute()`'s feature) |
| `ft` | the active feature (`PanTilt`, `RGB`, …) |
| `lg` | the layer group: 0 Values and Timings, 1 Phaser Overall, 2 Phaser Steps |
| `ly` | the layer (`Absolute`, `Fade`, `Phase`, …) |
| `en` | dual encoders 1–4 as grandMA3 assigns them on the encoder page shown: each encoder's attribute (grandMA3's short name) and its programmer value for the first selected fixture, `P:50.0/T:` (empty value: not in the programmer) |
| `eb` | the active feature group's encoder bank (user profile: EncoderBarPool → EncoderBar 1 → EncoderBank, one per feature group) |
| `ep` | the encoder page shown and how many the bank has, `1/2` (the page that holds the selected attribute) |
| `n` | a counter that makes every report new |

The line ends with a newline; OpenMidiEncoders (`ReportReader`) reads the file every 15 ms and uses a report only
when it is complete (ends with a newline) and new. What is in the file when OpenMidiEncoders starts is from before
and is skipped. The plugin counts as running while a report arrived in the last 3 s.

## The MA key fix

grandMA3 onPC without a command wing has no `MA1` virtual key, so every key function defined with the modifier
`MA1` loses its modifier and always matches: Preset gives FeatureGroup, Fixture gives FixtureType, Group gives Tag —
also with grandMA3's own keyboard shortcuts. When `MA1` is missing, the plugin's start points those functions at
`MA2`, the MA key onPC has, and prints *MA key fix: n key functions now use MA2*. Afterwards Preset → Preset →
Attribute and MA + Preset → FeatureGroup, as MA's help describes. Only grandMA3's in-memory key table changes; it
is rebuilt at every grandMA3 start (so the plugin has to run again, which it has to anyway).

## The desk lock

MA + MA + Pause needs both MA keys, and onPC has one. OpenMidiEncoders recognises its two MA keys + Pause and
sends `lock`; the plugin presses the computer keyboard's Pause key, which toggles grandMA3's desk lock. A command
cannot unlock the desk, which is why it is the keyboard key.

## Updating the plugin in a show

The copy in the show is the one that runs, so a new plugin needs a new import:

```
Delete Plugin "OpenMidiEncoders"
Import Plugin Library "OpenMidiEncoders.xml" At Plugin "OpenMidiEncoders"
Plugin "OpenMidiEncoders"
```

The grandMA3 page shows *grandMA3 runs an older plugin* while the reported version differs from the app's.
