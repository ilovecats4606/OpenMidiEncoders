# Actions

Every input — a MIDI mapping, a commandPad control, any API client — names an **action** by its id
(`controls.py`). The engine turns actions into grandMA3 input. `controls.parse()` accepts ids case-insensitively
and normalises them (`key:ma` → `key:MA1`); anything else is rejected with `unknown action '…'`.

| Action id | Takes | Group in the picker | What it is |
|---|---|---|---|
| `key:<NAME>` | press / release | Keys | a console key (table below) |
| `execkey:<executor>` | press / release | Executor keys | an executor's key; executors 101–499 except x00 (101–110, 201–210, 301–310, 401–410 in the picker) |
| `encoder:<1-5>:inner` | turns | Encoders | the inner ring (coarse) of dual encoder 1–5 |
| `encoder:<1-5>:outer` | turns | Encoders | the outer ring (fine) of dual encoder 1–5 |
| `encoder:<1-5>:key` | press / release | Encoders | pressing the inner knob (grandMA3's `ENCODER_INSIDE<n>` key) |
| `encoder:<1-5>:outerkey` | press / release | Encoders | the round dual encoder key next to it (`ENCODER_OUTSIDE<n>`) |
| `wheel` | turns | Encoders | the level wheel (256 detents per turn) |
| `knob:<executor>` | turns | Knobs | an executor knob (picker: 401–410, 301–310, the X knobs 291–298) |
| `knob:special:<n>` | turns | Knobs | a special executor's knob; `knob:special:5` = the Grand knob |
| `fader:<executor>` | a position 0…1, touch | Faders | an executor fader (picker: 201–210) |
| `fader:special:<n>` | a position 0…1, touch | Faders | a special executor fader; 1 and 2 = master faders XFade1 / XFade2 |

"Takes" decides what an input may do with it: keys are pressed and released, turns come as signed detent counts
(`clicks`), faders get a value (`set`) and a finger on / off (`touch`). Anything else is rejected
(*… cannot be turned*, *… is not a key*, *… takes press/release or turns, not a value*, *… is not a fader*).

## Console keys

Key codes are grandMA3 2.5.1.1's `Enums.VirtualKeyCode` (checked against a dump from grandMA3 in
`tests/fixtures/ma-2.5.1.1-enums.json`; identical on Windows and macOS).

| Id | Label | Code | | Id | Label | Code |
|---|---|---|---|---|---|---|
| `key:MA1`, `key:MA` | MA (1) | 2 | | `key:GOTO` | Goto | 55 |
| `key:MA2` | MA (2) | 2 | | `key:FIXTURE` | Fixture | 56 |
| `key:PREV` | Prev | 3 | | `key:CHANNEL` | Channel | 57 |
| `key:NEXT` | Next | 4 | | `key:GROUP` | Group | 58 |
| `key:SET` | Set | 5 | | `key:SEQUENCE` | Sequ | 59 |
| `key:UP` | Up | 6 | | `key:CUE` | Cue | 60 |
| `key:SELFIX` | SelFix | 7 | | `key:PRESET` | Preset | 61 |
| `key:DOWN` | Down | 8 | | `key:EDIT` | Edit | 62 |
| `key:MENU` | Menu | 9 | | `key:ASSIGN` | Assign | 63 |
| `key:HIGHLIGHT` | Highlt | 10 | | `key:TIME` | Time | 64 |
| `key:SOLO` | Solo | 11 | | `key:UPDATE` | Update | 65 |
| `key:FREEZE` | Freeze | 12 | | `key:STORE` | Store | 66 |
| `key:PREVIEW` | Prvw | 13 | | `key:NUM0` … `key:NUM9` | 0 … 9 | 67 … 76 |
| `key:BLIND` | Blind | 14 | | `key:PLUS` | + | 77 |
| `key:XKEYS` | Xkeys | 15 | | `key:THRU` | Thru | 78 |
| `key:PAGE_UP` | Page + | 16 | | `key:MINUS` | - | 79 |
| `key:PAGE_DOWN` | Page - | 17 | | `key:DOT` | . | 80 |
| `key:LIST` | List | 18 | | `key:IF` | If | 81 |
| `key:X1` … `key:X16` | X1 … X16 | 19 … 34 | | `key:AT` | At | 82 |
| `key:DEF_GO` | Go+ (large) | 37 | | `key:SLASH` | / | 83 |
| `key:DEF_PAUSE` | Pause (large) | 38 | | `key:PLEASE` | Please | 84 |
| `key:DEF_GOBACK` | Go- (large) | 39 | | `key:FULL` | Full | 85 |
| `key:PAUSE` | Pause | 40 | | `key:OOPS` | Oops | 86 |
| `key:GOBACK` | Go- | 41 | | `key:CLEAR` | Clear | 87 |
| `key:GO` | Go+ | 42 | | `key:ESC` | Esc | 88 |
| `key:LEARN` | Learn | 43 | | `key:USER1` | U1 | 99 |
| `key:GOBACKFAST` | <<< | 44 | | `key:USER2` | U2 | 100 |
| `key:GOFAST` | >>> | 45 | | | | |
| `key:ON` | On | 46 | | | | |
| `key:OFF` | Off | 47 | | | | |
| `key:MOVE` | Move | 48 | | | | |
| `key:COPY` | Copy | 49 | | | | |
| `key:DELETE` | Delete | 50 | | | | |
| `key:ALIGN` | Align | 51 | | | | |
| `key:STOMP` | Stomp | 52 | | | | |
| `key:HELP` | Help | 53 | | | | |
| `key:SELECT` | Select | 54 | | | | |

Other codes used internally: `EXEC` = 35 (a console's executor button, with its executor number), `EXECUTOR` =
144 (the *Executor* keyword key), encoder keys `ENCODER_INSIDE1` = 89 … `ENCODER_OUTSIDE5` = 98
(`ENCODER_INSIDEn` = 89 + 2(n−1), `ENCODER_OUTSIDEn` = 90 + 2(n−1)).

### The X keys

On a console the X keys are executors (grandMA3's help: *"All Xkeys behave like executors"*):

| X key | Executor | X key | Executor |
|---|---|---|---|
| X1 … X8 | 291 … 298 | X9 … X16 | 191 … 198 |

`key:X<n>` is therefore handled like `execkey:<executor>` (an executor button with the X key's own key code),
except while MA or Xkeys is held: then it is the plain key (MA + X1 = Clone, Xkeys + X1 = XKey 1). See
[behaviour](behaviour.md#executor-keys-and-x-keys).

## Turns

| Action | grandMA3 input (`DB::HWEncoderEntry`) | Detents per turn |
|---|---|---|
| `encoder:n:inner` | encoder type `5 + 2(n−1)` (Inside1 … Inside5) | 24 |
| `encoder:n:outer` | encoder type `6 + 2(n−1)` (Outside1 … Outside5) | 24 |
| `wheel` | type 0 (WheelMaster) | 256 (`hardware_configurations.xml`) |
| `knob:<executor>` | type 16 (Executor), naming the executor (`executor − 101`) | 24 |
| `knob:special:<n>` | type 16, naming the special executor (`n − 1`) | 24 |

A dual encoder turned while one of its keys is held is a *pressed* turn (see
[behaviour](behaviour.md#pressed-turns)).

## Encoder bar

| Action | Takes | Does in grandMA3 (through the plugin, on the press) |
|---|---|---|
| `featuregroup:<n>` | press | selects feature group n (1 Dimmer, 2 Position, … as numbered in the show), as tapping its tab |
| `layergroup:values` / `phaser` / `steps` | press | selects the layer group: Values and Timings, Phaser Overall, Phaser Steps |
| `encoderpage:next` / `prev` / `<n>` | press | shows the next / previous (wrapping) / n-th encoder page of the active feature group ("Gobo 1 of 2" → 2 of 2), as tapping grandMA3's page cell |
| `layer:<Layer>` | press | selects a layer: Absolute, Relative, Fade, Delay (Values and Timings); Speed, SpeedMaster, Phase, Measure, NShot (Phaser Overall); Accel, Decel, Transition, Width (Phaser Steps) |

They need the plugin (*The encoder bar needs the OpenMidiEncoders plugin in grandMA3* otherwise). They can be mapped
to MIDI like any button (group *Encoder bar* in the picker).

## Faders and touch

| Action | Position goes to | Touch frame bit |
|---|---|---|
| `fader:<executor>` | the plugin: `f <executor> <0..100>` → `SetFader` on the current page | `executor − 101` |
| `fader:special:<n>` | the plugin: `sf <n> <0..100>` → `SetFader` of SpecialExecutor n | `390 + n − 1` |

Positions are 0…1 in the API and rounded to 0.01 % for grandMA3. The touch frame is shown while any source
touches the fader ([behaviour](behaviour.md#faders-and-the-touch-frame)).

## The catalogue

`controls.catalogue()` lists every action the window's picker offers (and the API's `{"type": "actions"}`
returns), each with `id`, `label`, `group` and `input` (`button`, `relative`, `absolute`): all keys, the four
actions of each dual encoder, the wheel, knobs 401–410, 301–310, 291–298 and the Grand knob, faders 201–210 and
the two master faders, executor keys 101–110, 201–210, 301–310 and 401–410. Other valid ids (e.g. `fader:115`,
`execkey:415`) can be typed into the picker or sent by apps.
