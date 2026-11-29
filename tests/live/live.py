"""Live check against a running grandMA3 onPC 2.5.1.1, OpenMidiEncoders and commandPad.

It drives commandPad over its WebSocket exactly like a browser (so every input goes commandPad ->
OpenMidiEncoders -> grandMA3) and reads grandMA3's state through the dev Lua bridge (dev/bridge.lua must
run in grandMA3: Lua "dofile('<repo>/OpenMidiEncoders/dev/bridge.lua')"; Windows or macOS). If a loopMIDI port and a
MIDI mapping for the Group key exist, MIDI is checked too.
Use a disposable show: it selects fixtures, sets values, moves faders and assigns executor 301.

    python tests/live/live.py [ws://localhost:8090/sync]
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

import aiohttp

DEV = Path(__file__).resolve().parents[2] / "dev"
URL = sys.argv[1] if len(sys.argv) > 1 else "ws://localhost:8090/sync"
results: list[tuple[str, bool, str]] = []


# ---- dev bridge: run Lua in grandMA3, P(...) prints back ------------------------------------------
async def lua(code: str, timeout: float = 8.0) -> str:
    out = DEV / "out.txt"
    out.unlink(missing_ok=True)
    (DEV / "cmd.tmp").write_text(code, encoding="utf-8")
    os.replace(DEV / "cmd.tmp", DEV / "cmd.lua")
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if out.exists():
            await asyncio.sleep(0.02)
            lines = out.read_text(encoding="utf-8").split("\n")
            last = lines.pop()
            if last.startswith("#ERR"):
                raise RuntimeError(f"Lua: {last}")
            return "\n".join(lines)
        await asyncio.sleep(0.025)
    raise RuntimeError("dev bridge timeout (is dev/bridge.lua running in grandMA3?)")


async def lua_num(expr: str) -> float:
    return float((await lua(f"P({expr})")).strip().split("\t")[0])


async def cmd_text() -> str:
    return (await lua('P("["..CmdObj().CmdText.."]")')).strip()


async def last_cmd() -> str:
    return (await lua('P(CmdObj():Get("LastCommand", Enums.Roles.Display))')).strip()


async def dimmer() -> float:
    return await lua_num('(function() local ui = GetUIChannelIndex(SelectionFirst(), GetAttributeIndex("Dimmer")); '
                         'local p = ui and GetProgPhaser(ui, false); return p and p[1] and p[1].absolute or -1 end)()')


async def modal() -> str:
    return (await lua('local m = GetTopModal(); P(m and m:GetClass() or "none")')).strip()


async def close_modals():
    await lua('for i = 1, 4 do if GetTopModal() then Keyboard(1, "press", "Escape"); Keyboard(1, "release", "Escape"); '
              'coroutine.yield(0.3) end end P(GetTopModal() and "open" or "none")')


# ---- a browser ------------------------------------------------------------------------------------
class Pad:
    def __init__(self, ws):
        self.ws = ws
        self.inbox: list[dict] = []
        self.last: dict[str, dict] = {}
        self.reader = asyncio.ensure_future(self._read())

    async def _read(self):
        async for msg in self.ws:
            m = json.loads(msg.data)
            self.inbox.append(m)
            self.last[m["t"]] = m

    async def send(self, **m):
        await self.ws.send_json(m)

    async def press(self, control: str, hold: float = 0.04):
        await self.send(t="btn", id=control, down=True)
        await asyncio.sleep(hold)
        await self.send(t="btn", id=control, down=False)
        await asyncio.sleep(0.06)

    async def keys(self, *controls: str):
        for c in controls:
            await self.press(c)
        await asyncio.sleep(0.12)


async def until(pred, timeout: float = 3.0, what: str = "condition"):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        r = pred()
        if asyncio.iscoroutine(r):
            r = await r
        if r:
            return r
        await asyncio.sleep(0.04)
    raise RuntimeError(f"timeout waiting for {what}")


async def check(name: str, fn):
    try:
        detail = await fn()
        results.append((name, True, detail or ""))
        print(f"PASS  {name}" + (f"  ({detail})" if detail else ""), flush=True)
    except Exception as e:  # noqa: BLE001 - every failure is reported
        results.append((name, False, str(e)))
        print(f"FAIL  {name}  {e}", flush=True)


def expect_eq(got, want, what: str) -> str:
    if got != want:
        raise AssertionError(f"{what}: got {got!r}, want {want!r}")
    return f"{what} = {got!r}"


async def _eq(text, want: str) -> bool:
    return (await text).strip() == want


def near(got: float, want: float, tol: float, what: str) -> str:
    if abs(got - want) > tol:
        raise AssertionError(f"{what}: got {got}, want {want} ±{tol}")
    return f"{what} {got:.3f}"


# ===================================================================================================
async def main() -> int:
    async with aiohttp.ClientSession() as session, session.ws_connect(URL) as ws:
        pad = Pad(ws)

        async def linked():
            link = await until(lambda: (m := pad.last.get("link")) and m["ome"] == "connected"
                               and m["ma"]["state"] == "connected" and m["plugin"] and m, 8, "link")
            return f"{link['ma']['text']}; plugin running"
        await check("commandPad is linked to OpenMidiEncoders, grandMA3 and the plugin", linked)

        async def plugin_reimport():
            sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
            from openmidiencoders.ma import plugin
            plugin.install()
            # what a user does to update it: delete the running copy, import, start (no "stop" first)
            await lua(f"Cmd('Delete Plugin \"OpenMidiEncoders\" /NoConfirm') coroutine.yield(0.5) "
                      f"Cmd('{plugin.IMPORT_COMMAND}') coroutine.yield(0.5) Cmd('Plugin \"OpenMidiEncoders\"') P(1)")
            await asyncio.sleep(4)  # longer than the app's plugin timeout: a stopped loop would show by now
            link = pad.last.get("link") or {}
            if not link.get("plugin"):
                raise AssertionError("the plugin is not running after Delete Plugin, import, Plugin")
            return "running again after Delete Plugin, import and Plugin"
        await check("plugin: delete, import and start again (no stop first)", plugin_reimport)

        await close_modals()
        await pad.keys("btn_esc", "btn_esc")
        await lua('if not GetExecutor(201) or not GetExecutor(301) or not GetExecutor(291) then '
                  'Cmd("ClearAll") Cmd("Fixture 1 At 50") Cmd("Store Sequence 1 /Overwrite") '
                  'Cmd("Assign Sequence 1 At Executor 201 /NoConfirm") Cmd("Assign Sequence 1 At Executor 301 /NoConfirm") '
                  'Cmd("Assign Sequence 1 At Executor 291 /NoConfirm") Cmd("ClearAll") end P(1)')

        async def command_keys():
            await pad.keys("btn_fixture", "num_1", "num_thru", "num_3", "num_at", "num_5", "num_0")
            expect_eq(await cmd_text(), "[Fixture 1 Thru 3 At 50]", "command line")
            await pad.keys("num_please")
            await asyncio.sleep(0.3)
            return expect_eq(await last_cmd(), "OK: Fixture 1 Thru 3 At 50", "last command")
        await check("command keys: Fixture 1 Thru 3 At 50 Please", command_keys)

        async def ma_key():
            await pad.keys("btn_esc", "btn_preset")
            a = await cmd_text()
            await pad.keys("btn_preset")
            b = await cmd_text()
            await pad.keys("btn_esc")
            await pad.send(t="btn", id="num_ma", down=True)
            await asyncio.sleep(0.06)
            await pad.press("btn_preset")
            await pad.send(t="btn", id="num_ma", down=False)
            await asyncio.sleep(0.15)
            c = await cmd_text()
            await pad.keys("btn_esc")
            expect_eq(" ".join([a, b, c]), "[Preset ] [Attribute ] [FeatureGroup ]", "keywords")
            return "Preset / Attribute / FeatureGroup"
        await check("Preset, Preset Preset = Attribute, MA + Preset = FeatureGroup (MA key fix)", ma_key)

        async def clear():
            await pad.keys("btn_fixture", "num_7")
            expect_eq(await cmd_text(), "[Fixture 7]", "before")
            await pad.keys("btn_clear")
            return expect_eq(await cmd_text(), "[]", "after Clear")
        await check("Clear clears the command line", clear)

        await pad.keys("btn_esc", "btn_fixture", "num_1", "num_at", "num_5", "num_0", "num_please")
        await asyncio.sleep(0.3)

        # dual encoder 1 must work the Dimmer (the encoder bar keeps whatever feature was used last)
        await lua('Cmd("FeatureGroup \\"Dimmer\\"") P(1)')

        async def inner_turn():
            before = await dimmer()
            await pad.send(t="turn", id="dual_encoder_1", ring="inner", clicks=5)
            await asyncio.sleep(0.4)
            return near(await dimmer() - before, 5, 0.01, "dimmer change")
        await check("dual encoder 1 inner: +1 % per detent on Dimmer", inner_turn)

        async def outer_turn():
            before = await dimmer()
            await pad.send(t="turn", id="dual_encoder_1", ring="outer", clicks=5)
            await asyncio.sleep(0.4)
            d = await dimmer() - before
            if not 0 < d < 5:
                raise AssertionError(f"outer change {d}")
            return f"dimmer +{d:.3f} for 5 outer detents"
        await check("dual encoder 1 outer: fine steps", outer_turn)

        async def tap():
            await close_modals()
            await pad.send(t="ekey", id="dual_encoder_1", down=True)
            await asyncio.sleep(0.06)
            await pad.send(t="ekey", id="dual_encoder_1", down=False)
            m = await until(lambda: modal_open(), 3, "calculator")
            await close_modals()
            return f"modal {m}"

        async def modal_open():
            m = await modal()
            return m != "none" and m
        await check("inner knob tap opens MA's calculator", tap)

        async def hold_turn():
            await close_modals()
            before = await dimmer()
            await pad.send(t="ekey", id="dual_encoder_1", down=True)
            await asyncio.sleep(0.45)
            await pad.send(t="turn", id="dual_encoder_1", ring="inner", clicks=2)
            await asyncio.sleep(0.2)
            await pad.send(t="ekey", id="dual_encoder_1", down=False)
            await asyncio.sleep(0.6)
            d = await dimmer() - before
            if (m := await modal()) != "none":
                await close_modals()
                raise AssertionError(f"a {m} opened after a pressed turn")
            if not d > 2.5:
                raise AssertionError(f"pressed turn changed dimmer by {d} (a plain turn would be 2)")
            return f"2 pressed detents = +{d:.2f} %, no calculator"
        await check("press and hold, then turn: pressed turns, no calculator on release", hold_turn)

        async def round_key():
            await close_modals()
            await pad.press("dual_encoder_1_press", 0.06)
            m = await until(lambda: modal_open(), 3, "calculator")
            await close_modals()
            return f"modal {m}"
        await check("round dual encoder key opens the calculator", round_key)

        async def wheel():
            before = await dimmer()
            await pad.send(t="turn", id="level_wheel", clicks=-64)
            await asyncio.sleep(0.4)
            d = await dimmer() - before
            if not -20 < d < -5:
                raise AssertionError(f"level wheel changed dimmer by {d}")
            return f"-64 detents = {d:.3f} %"
        await check("level wheel on the selection's dimmer", wheel)

        async def fader():
            await pad.send(t="touch", id="fader_exec_1", down=True)
            for v in (0.1, 0.2, 0.3):
                await pad.send(t="fader", id="fader_exec_1", v=v)
                await asyncio.sleep(0.03)
            await pad.send(t="touch", id="fader_exec_1", down=False)
            await asyncio.sleep(0.4)
            return near(await lua_num("GetExecutor(201):GetFader({})"), 30, 0.05, "exec 201 fader")
        await check("executor fader 201 (plugin)", fader)

        async def touch_frame():
            def touched():  # executors grandMA3 shows as touched (white frame): ExecutorKeyStatus.FaderStatus
                return lua('local s = Root():Children()[22]:Children()[1]:Get("FaderStatus") local t = {} '
                           'for i = 1, 433 do if s[i] then t[#t + 1] = i end end P(table.concat(t, ","))')
            if before := (await touched()).strip():
                raise AssertionError(f"touched before the test: {before}")
            await pad.send(t="touch", id="fader_exec_1", down=True)
            await pad.send(t="touch", id="fader_master_1", down=True)
            await until(lambda: _eq(touched(), "101,391"), 3, "frames on executor 201 and master fader 1")
            await pad.send(t="touch", id="fader_exec_1", down=False)
            await until(lambda: _eq(touched(), "391"), 3, "executor 201's frame gone")
            await pad.send(t="touch", id="fader_master_1", down=False)
            await until(lambda: _eq(touched(), ""), 3, "no frame left")
            return "white frame on 201 and SM1 while touched, gone when let go"
        await check("fader touch: grandMA3's white touch frame", touch_frame)

        async def motor():
            pad.inbox.clear()
            await lua('GetExecutor(201):SetFader({value = 77, token = "FaderMaster"})')
            m = await until(lambda: next((x for x in pad.inbox if x["t"] == "fader" and x["id"] == "fader_exec_1"
                                          and abs(x["v"] - 0.77) < 0.002), None), 3, "fader feedback")
            return f"fader_exec_1 -> {m['v']}"
        await check("motor fader: grandMA3 moving executor 201 moves the pad's fader", motor)

        async def led_colour():
            await lua('Cmd("Off Executor 201")')
            await asyncio.sleep(0.6)  # the colour of the previous state can still be on its way
            off = await until(lambda: (pad.last.get("macolors") or {}).get("faders", {}).get("fader_exec_1"), 3, "colour")
            await lua('Cmd("Go+ Executor 201")')
            on = await until(lambda: (c := pad.last["macolors"]["faders"].get("fader_exec_1")) != off and c, 3, "change")
            await lua('Cmd("Off Executor 201")')
            await until(lambda: pad.last["macolors"]["faders"].get("fader_exec_1") == off, 3, "colour back")
            return f"off {off} -> running {on}"
        await check("executor 201's LED colour comes from grandMA3", led_colour)

        async def empty():
            return expect_eq(pad.last["macolors"]["faders"].get("fader_exec_5"), None, "fader_exec_5 colour")
        await check("empty executor: fader LEDs dark", empty)

        async def master():
            # master fader 1 is the selected sequence's master: without a selected sequence it has no level
            await lua('Cmd("Select Sequence 1") P(1)')
            await asyncio.sleep(1)  # the Go+ / Off just before moves the selected sequence's crossfade
            await pad.send(t="fader", id="fader_master_1", v=0.42)
            read = 'ObjectList("SpecialExecutor 1")[1]:GetFader({})'
            try:
                v = await until(lambda: lua_num(read), 0.1)
                end = time.monotonic() + 2
                while abs(v - 42) > 0.05 and time.monotonic() < end:
                    await asyncio.sleep(0.1)
                    v = await lua_num(read)
            finally:
                await pad.send(t="fader", id="fader_master_1", v=1)
                await asyncio.sleep(0.3)
            return near(v, 42, 0.05, "special executor 1")
        await check("master fader 1 (special executor 1, plugin)", master)

        async def grand():
            before = await lua_num('ObjectList("SpecialExecutor 5")[1]:GetFader({})')
            await pad.send(t="turn", id="rotary_menu", clicks=-5)
            await asyncio.sleep(0.5)
            after = await lua_num('ObjectList("SpecialExecutor 5")[1]:GetFader({})')
            await pad.send(t="turn", id="rotary_menu", clicks=5)
            await asyncio.sleep(0.4)
            if not after < before:
                raise AssertionError(f"grand master {before} -> {after}")
            return f"grand master {before} -> {after} -> back"
        await check("Grand knob (hardware input, executor encoder)", grand)

        async def knob():
            await lua('GetExecutor(301):SetFader({value = 50, token = "FaderMaster"})')
            await asyncio.sleep(0.4)
            before = await lua_num("GetExecutor(301):GetFader({})")
            await pad.send(t="turn", id="rotary_exec_mid_1", clicks=3)
            await asyncio.sleep(0.5)
            after = await lua_num("GetExecutor(301):GetFader({})")
            if not after > before:
                raise AssertionError(f"exec 301 {before} -> {after}")
            return f"exec 301 {before} -> {after}"
        await check("executor knob 301 (hardware input, executor encoder)", knob)

        async def clone():
            await pad.keys("btn_esc")
            await pad.send(t="btn", id="btn_ma", down=True)
            await asyncio.sleep(0.06)
            await pad.press("btn_x1")
            await pad.send(t="btn", id="btn_ma", down=False)
            await asyncio.sleep(0.2)
            t = await cmd_text()
            await pad.keys("btn_esc")
            return expect_eq(t, "[Clone ]", "command line")
        await check("MA + X1 = Clone (console X key)", clone)

        async def x_keys():
            async def running():
                return (await lua("P(DataPool().Sequences[1]:HasActivePlayback())")).strip() == "true"

            def x1_color():
                return ((pad.last.get("macolors") or {}).get("keys") or {}).get("btn_x1")

            await lua('Cmd("Off Sequence 1") P(1)')
            await pad.keys("btn_esc", "btn_esc")
            await until(lambda: x1_color() is not None, 3, "X1 lit in executor 291's colour")
            off = x1_color()
            await pad.press("btn_x1", 0.1)
            await until(running, 3, "X1 to start executor 291 (Sequence 1)")
            expect_eq(await cmd_text(), "[]", "command line after X1")
            await until(lambda: x1_color() not in (None, off), 3, "X1 brighter while it runs")
            on = x1_color()
            await pad.keys("btn_off", "btn_x1")  # a command waiting: X1 is its executor (Off Page n.291)
            await asyncio.sleep(0.4)
            expect_eq(await cmd_text(), "[]", "command line after Off X1")
            if await running():
                raise AssertionError("Off X1 did not switch executor 291 off")
            await pad.press("btn_x9")  # executor 191: nothing assigned, nothing happens
            await asyncio.sleep(0.3)
            expect_eq(await cmd_text(), "[]", "command line after the empty X9")
            return f"X1 ran executor 291 (LED {off} -> {on}); Off X1 ran {await last_cmd()}; empty X9 did nothing"
        await check("X keys are executors 291-298 / 191-198, lit in their executor's colour", x_keys)

        async def fixed_executor():
            def colour():
                return ((pad.last.get("macolors") or {}).get("faders") or {}).get("fader_exec_1")
            await lua('Cmd("Page 6") Cmd("Go+ Page 6.201") P(1)')
            await asyncio.sleep(1)  # the running colour, not the one from before Go+
            on = await until(lambda: colour(), 3, "executor 201's colour")
            try:
                await lua('GetExecutor(201).Fix = true Cmd("Page 7") P(1)')  # Fix: 201 stays on its fader
                await asyncio.sleep(1)
                after = await until(lambda: colour(), 3, "the fixed executor's colour on another page")
            finally:
                await lua('Cmd("Page 6") GetExecutor(201).Fix = false Cmd("Off Page 6.201") P(1)')
                await asyncio.sleep(0.5)
            return expect_eq(after, on, "fader 201 colour on page 7 (fixed)")
        await check("a fixed executor keeps its LED colour on another page (Fix)", fixed_executor)

        async def encoder_bar():
            def bar():
                return (pad.last.get("encbar") or {}).get("bar")
            await lua('Cmd("Fixture 1 Thru 3") P(1)')
            b = await until(lambda: bar() and bar()["groups"] and bar(), 3, "the encoder bar")
            names = [g["name"] for g in b["groups"]]
            color = next(g["no"] for g in b["groups"] if g["name"] == "Color")
            try:
                await pad.press(f"eb_fg_{color}")
                await until(lambda: (bar() or {}).get("group") == color, 3, "Color selected in grandMA3")
                await pad.press("eb_lg_phaser")
                await until(lambda: (bar() or {}).get("layerGroup") == "phaser", 3, "the Phaser layer group")
                await pad.press("eb_ly_Speed")
                await until(lambda: (bar() or {}).get("layer") == "Speed", 3, "the Speed layer")
                encoders = [e["attribute"] for e in bar()["encoders"]]
                # encoder pages: the Gobo bank of these fixtures has two ("Gobo 1 of 2"); the page cell turns them
                gobo = next(g["no"] for g in b["groups"] if g["name"] == "Gobo")
                await pad.press(f"eb_fg_{gobo}")
                await until(lambda: (bar() or {}).get("group") == gobo and (bar() or {}).get("pages"), 3, "Gobo's pages")
                first, pages = bar()["page"], bar()["pages"]
                if pages > 1:
                    page1 = [e["attribute"] for e in bar()["encoders"]]
                    await pad.press("eb_ep_next")
                    await until(lambda: (bar() or {}).get("page") == first % pages + 1, 3, "the next encoder page")
                    page2 = [e["attribute"] for e in bar()["encoders"]]
                    await pad.press("eb_ep_next")
                    await until(lambda: (bar() or {}).get("page") == first, 3, "back to the first page")
                    encoders = f"{encoders}; Gobo pages {page1} / {page2}"
            finally:
                await lua('CurrentProfile().ProgrammingLayerGroup = 0 CurrentProfile().ProgrammingLayer = "Absolute" '
                          'Cmd("ClearAll") P(1)')
            return f"tabs {names}; Color, Phaser Overall, Speed selected from the pad; encoders {encoders}"
        await check("grandMA3's encoder bar: feature groups, layer groups and layers from the pad", encoder_bar)

        async def encoder_leds():
            await pad.keys("btn_esc", "btn_fixture", "num_1", "num_please")
            enc = await until(lambda: ((pad.last.get("macolors") or {}).get("encoders") or {}).get("dual_encoder_1"),
                              3, "encoder colour")
            if not enc.get("outer"):
                raise AssertionError(f"no outer colour: {enc}")
            return f"encoder 1 inner {enc['inner']} outer {enc['outer']}"
        await check("dual encoder LED colours come from grandMA3", encoder_leds)

        async def execkey():
            async def running():
                return (await lua("P(DataPool().Sequences[1]:HasActivePlayback())")).strip() == "true"
            await lua('GetExecutor(201).Key = "Go+" Cmd("Off Sequence 1") P(1)')  # the check needs a Go+ key
            await pad.keys("btn_esc", "btn_esc")
            await pad.press("btn_exec_1_go", 0.1)  # executor 201's key (Go+)
            await until(running, 3, "executor 201's key to start Sequence 1")
            await pad.keys("btn_off", "btn_exec_1_go")  # a command waiting: the key is its executor
            await asyncio.sleep(0.4)
            expect_eq(await cmd_text(), "[]", "command line after Off + executor key")
            if await running():
                raise AssertionError("Off + executor 201's key did not switch it off")
            return f"executor 201's key started Sequence 1; Off + the key ran {await last_cmd()}"
        await check("executor keys: the executor's key, or the executor for a waiting command", execkey)

        async def execkey_commands():
            # executor keys as a console's: Copy 201 202, Move 202 203, Delete 203 run as grandMA3 itself runs them
            async def obj(n):
                return (await lua(f'local e = GetExecutor({n}) P(e and e.Object and e.Object.name or "-")')).strip()
            await lua('Cmd("ClearAll") for _, n in ipairs({202, 203}) do if GetExecutor(n) then '
                      'Cmd("Delete Executor " .. n .. " /NoConfirm") end end Cmd("Off Sequence 1") P(1)')
            await pad.keys("btn_esc", "btn_copy", "btn_exec_1_go")
            expect_eq((await cmd_text()).split(" ")[0], "[Copy", "command line after Copy + executor 201's key")
            await pad.keys("btn_exec_2_go")
            copied = await last_cmd()
            expect_eq(await obj(202), await obj(201), f"executor 202 after {copied!r}")
            await pad.keys("btn_move", "btn_exec_2_go", "btn_exec_3_go")
            moved = await last_cmd()
            expect_eq((await obj(202), await obj(203)), ("-", await obj(201)), f"executors 202, 203 after {moved!r}")
            await pad.keys("btn_delete", "btn_exec_3_go")
            deleted = await last_cmd()
            expect_eq(await obj(203), "-", f"executor 203 after {deleted!r}")
            expect_eq(await cmd_text(), "[]", "command line")
            if (await lua("P(DataPool().Sequences[1]:HasActivePlayback())")).strip() == "true":
                raise AssertionError("an executor key in a command started its sequence")
            return f"{copied}; {moved}; {deleted}"
        await check("executor keys in commands: Copy, Move, Delete like a console", execkey_commands)

        async def motor_faders():
            def level():  # the last level of executor 205's fader the pad was told
                for m in reversed(pad.inbox):
                    if m.get("t") == "fader" and m.get("id") == "fader_exec_5":
                        return m["v"]
                return (pad.last.get("init") or {}).get("state", {}).get("faders", {}).get("fader_exec_5")

            await lua('Cmd("ClearAll") if GetExecutor(205) then Cmd("Delete Executor 205 /NoConfirm") end P(1)')
            await lua('Cmd("Fixture 1 At 40") Cmd("Store Executor 205 /NoConfirm") Cmd("ClearAll") P(1)')
            await until(lambda: level() == 1.0, 4, "executor 205's fader at 100 % after Store")
            name = (await lua('local e = GetExecutor(205) P(e and e.Object and e.Object.name or "")')).strip()
            await lua('Cmd("Delete Executor 205 /NoConfirm") P(1)')
            await until(lambda: level() == 0.0, 4, "executor 205's fader at 0 once it is empty")
            await pad.send(t="touch", id="fader_exec_5", down=True)
            await pad.send(t="fader", id="fader_exec_5", v=0.6)
            await asyncio.sleep(0.2)
            await pad.send(t="touch", id="fader_exec_5", down=False)
            await until(lambda: level() == 0.0, 3, "the empty fader back at 0 after it is let go")
            if name:
                await lua(f'Cmd("Delete Sequence \\"{name}\\" /NoConfirm") P(1)')
            return f"Store: 205 to 100 % ({name}); deleted: to 0; moved by hand while empty: back to 0"
        await check("motor faders: Store on an empty executor, a deleted executor", motor_faders)

        async def double_menu():
            ma_data = (Path.home() / "MALightingTechnology" if sys.platform == "darwin"
                       else Path(os.environ.get("ProgramData", "C:/ProgramData")) / "MALightingTechnology")
            shows = ma_data / "gma3_2.5.1" / "shared" / "shows"

            def newest():
                return max((f.stat().st_mtime, f.name) for f in shows.glob("*.show"))
            before = newest()
            for _ in range(2):
                await pad.press("btn_menu", 0.04)
                await asyncio.sleep(0.08)
            saved = await until(lambda: newest() != before and newest(), 5, "the show file to be saved")
            await close_modals()
            return f"{saved[1]} saved"
        await check("Menu pressed twice quickly saves the show (double press)", double_menu)

        async def desk_lock():
            try:
                for turn in ("locked", "unlocked"):
                    await pad.send(t="btn", id="btn_ma", down=True)
                    await pad.send(t="btn", id="num_ma", down=True)
                    await asyncio.sleep(0.05)
                    await pad.press("btn_pause", 0.05)
                    await pad.send(t="btn", id="num_ma", down=False)
                    await pad.send(t="btn", id="btn_ma", down=False)
                    want = "true" if turn == "locked" else "false"
                    end = time.monotonic() + 3
                    while (await lua("P(DeskLocked())")).strip() != want:
                        if time.monotonic() > end:
                            raise AssertionError(f"desk not {turn}")
                        await asyncio.sleep(0.1)
                return "locked, then unlocked"
            finally:
                if (await lua("P(DeskLocked())")).strip() == "true":  # never leave the desk locked
                    await lua('Keyboard(1, "press", "Pause") Keyboard(1, "release", "Pause")')
        await check("MA + MA + Pause toggles the desk lock", desk_lock)

        async def desk_lock_off():
            await pad.send(t="settings", v={"deskLock": False})
            await asyncio.sleep(0.3)
            try:
                await pad.send(t="btn", id="btn_ma", down=True)
                await pad.send(t="btn", id="num_ma", down=True)
                await asyncio.sleep(0.05)
                await pad.press("btn_pause", 0.05)
                await pad.send(t="btn", id="num_ma", down=False)
                await pad.send(t="btn", id="btn_ma", down=False)
                await asyncio.sleep(0.5)
                expect_eq((await lua("P(DeskLocked())")).strip(), "false", "desk locked")
                return expect_eq((await cmd_text()).strip("[]").split(" ")[0], "Fix", "command line (MA + Pause)")
            finally:
                if (await lua("P(DeskLocked())")).strip() == "true":
                    await lua('Keyboard(1, "press", "Pause") Keyboard(1, "release", "Pause")')
                await pad.send(t="settings", v={"deskLock": True})
                await pad.keys("btn_esc", "btn_esc")
        await check("desk lock switched off in commandPad: MA + MA + Pause is just MA + Pause", desk_lock_off)

        def lit(control):
            return ((pad.last.get("keys") or {}).get("lit") or {}).get(control)

        async def backlights_modes():
            await pad.keys("btn_esc", "btn_esc")
            await lua('Cmd("Fixture 1")')
            await until(lambda: lit("btn_clear") == "on", 3, "Clear lit with a selection")
            await pad.press("btn_highlt")
            await until(lambda: lit("btn_highlt") == "on", 3, "Highlt lit")
            await pad.press("btn_highlt")
            await until(lambda: lit("btn_highlt") is None, 3, "Highlt dark again")
            return "Clear with a selection, Highlt while highlight is on"
        await check("backlights: modes (Highlt) and Clear", backlights_modes)

        async def seen(want: dict, timeout: float, what: str):
            """Every control in `want` shows its state at the same moment (None = dark)."""
            await until(lambda: all(lit(c) == v for c, v in want.items()), timeout, what)

        async def backlights_flashing():
            await pad.keys("btn_esc", "btn_esc")
            await pad.keys("btn_edit")
            await asyncio.sleep(0.6)
            expect_eq(lit("btn_edit"), None, "Edit after it was pressed")
            await pad.keys("btn_esc", "btn_esc")
            value = 11 + int(time.time()) % 70  # a value the running cue does not hold yet: something to update
            await lua(f'Cmd("Off Sequence 1") coroutine.yield(0.3) Cmd("Go+ Sequence 1") coroutine.yield(1) '
                      f'Cmd("Fixture 1 At {value}") P(1)')
            await seen({"btn_update": "on"}, 5, "Update on")
            await seen({"btn_update": None}, 3, "Update off (flashing)")
            await lua('Cmd("Off Sequence 1") Cmd("ClearAll") Cmd("EditRecipe")')
            await seen({"btn_edit": "on", "btn_esc": None}, 3, "Edit on, Esc off")
            await seen({"btn_edit": None, "btn_esc": "on"}, 3, "Esc on, Edit off")
            await pad.keys("btn_esc", "btn_esc")
            await close_modals()
            await until(lambda: lit("btn_edit") is None and lit("btn_esc") is None, 3, "Edit and Esc dark")
            return "Edit dark after a press; Update flashes with values; Edit and Esc alternate in edit recipe"
        await check("backlights: as grandMA3 sets them, flashing included", backlights_flashing)

        async def backlights_elsewhere():
            await lua('Cmd("Blind On")')
            await until(lambda: lit("btn_blind") == "on", 3, "Blind lit")
            await lua('Cmd("Blind Off")')
            await until(lambda: lit("btn_blind") is None, 3, "Blind dark")
            await pad.send(t="btn", id="btn_ma", down=True)
            await until(lambda: lit("btn_ma") == "on", 3, "MA lit while held")
            ma2 = lit("num_ma")
            await pad.send(t="btn", id="btn_ma", down=False)
            await until(lambda: lit("btn_ma") is None, 3, "MA dark after release")
            expect_eq(ma2, None, "the other MA key while one is held")
            return "Blind switched in grandMA3 lights on the pad; the held MA key lights, the other does not"
        await check("backlights: a mode switched in grandMA3, the MA keys", backlights_elsewhere)

        async def every_key():
            sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "commandpad" / "src"))
            from commandpad import wing

            # mode keys are pressed again to switch the mode back (Prvw once: twice quickly is a double press,
            # Preview Toggle); U1 / U2 (the bar mode) are left out: how many presses bring the bar back
            # depends on the show; Oops is left out: it is grandMA3's undo and would undo show changes
            times = {"btn_highlt": 2, "btn_solo": 2, "btn_freeze": 2, "btn_blind": 2}
            skip = {"btn_xkeys", "btn_page_plus", "btn_oops"}
            pad.inbox.clear()
            for control in [c for c in wing.KEYS if c not in skip]:
                for _ in range(times.get(control, 1)):
                    await pad.press(control, 0.03)
                if control != "btn_esc":
                    await pad.press("btn_esc", 0.02)
                    await pad.press("btn_esc", 0.02)
            await asyncio.sleep(0.5)
            await close_modals()
            await pad.keys("btn_esc", "btn_esc")
            notices = [x["text"] for x in pad.inbox if x["t"] == "notice"]
            if notices:
                raise AssertionError(f"{len(notices)} refused: {notices[:3]}")
            return f"{len(wing.KEYS) - len(skip)} keys pressed and released, none refused"
        await check("grandMA3 takes every console key of the pad", every_key)

        async def midi():
            import mido

            settings_file = (Path.home() / "Library" / "Application Support" if sys.platform == "darwin"
                             else Path(os.environ["APPDATA"])) / "OpenMidiEncoders" / "settings.json"
            settings = json.loads(settings_file.read_text()) if settings_file.exists() else {}
            b = next((b for b in settings.get("bindings", []) if b["action"] == "key:GROUP" and b["message"] == "note"
                      and b["enabled"]), None)
            out = next((p for p in mido.get_output_names() if b and p.rsplit(" ", 1)[0] == b["port"].rsplit(" ", 1)[0]),
                       None)
            if not b or not out:
                return "skipped: no loopMIDI port with a Group note mapping"
            if not any(i.rsplit(" ", 1)[0] == b["port"].rsplit(" ", 1)[0] for i in settings.get("midi_inputs", [])):
                return f"skipped: {b['port']} is not chosen as a MIDI input in OpenMidiEncoders"
            await pad.keys("btn_esc")
            with mido.open_output(out) as port:
                ch = max(0, b["channel"] - 1)
                port.send(mido.Message("note_on", note=b["number"], velocity=127, channel=ch))
                await asyncio.sleep(0.05)
                port.send(mido.Message("note_off", note=b["number"], channel=ch))
            await asyncio.sleep(0.3)
            t = await cmd_text()
            await pad.keys("btn_esc")
            return expect_eq(t, "[Group ]", f"command line after note {b['number']} on {out}")
        await check("MIDI note mapped to Group (loopMIDI -> OpenMidiEncoders)", midi)

        pad.reader.cancel()

    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} live checks passed")
    (Path(__file__).with_name("last-run.json")).write_text(json.dumps(
        {"when": time.strftime("%Y-%m-%d %H:%M:%S"), "results": [
            {"name": n, "ok": ok, "detail": d} for n, ok, d in results]}, indent=2), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
