--[[
  OpenMidiEncoders - grandMA3 plugin (grandMA3 onPC 2.5.1.1)

  The OpenMidiEncoders app gives grandMA3 hardware input (keys, encoders, knobs) through its native
  agent. This plugin does the things that need Lua inside grandMA3:

  * Faders. grandMA3 has no hardware fader event an app could inject, so faders are set with MA's own
    SetFader (each executor's own fader function: Master, XFade, Temp, ...). Lines in
    <gma3_library>/OpenMidiEncoders/inbox.txt, written by the app:
        f <executor> <0..100>     executor fader on the current page (e.g. f 201 55.5)
        sf <n> <0..100>           special executor fader (1, 2 = master faders XFade1/2)
        lock                      toggle the desk lock (see below)
        press <executor>          an X key: Press / Unpress Executor (the executor's own key function)
        unpress <executor>
        ping                      the app is running (sent every second while the inbox is empty)
  * Report. Every 30 ms when something changed, and at least once a second: the current executor page,
    the fader positions of executors 201-210 and of special executors 1, 2 and 5, and the first word
    of the command line (an X key names its executor while a command waits). One line in
    <gma3_library>/OpenMidiEncoders/report.txt, which the app reads; written only while the app is
    running (it wrote to the inbox in the last 3 s).
  * MA key fix. grandMA3 onPC without a wing has no MA1 virtual key, so every key function that needs
    "MA1 held" loses its modifier and always matches (Preset gives FeatureGroup, Fixture gives
    FixtureType - also with MA's own keyboard shortcuts). When MA1 is missing the plugin points those
    functions at MA2, the MA key that exists. This changes only MA's in-memory key table (rebuilt at
    every start).
  * Desk lock. MA + MA + Pause needs both MA keys, and onPC has only one. The app recognises its two MA
    keys + Pause and sends "lock"; the plugin presses the computer keyboard's Pause key, which toggles
    the desk lock (a command cannot unlock it).

  Start once after every grandMA3 start: tap it, or  Plugin "OpenMidiEncoders".
  Arguments: "start", "stop", "status".
]]

local pluginName    = select(1, ...)
local componentName = select(2, ...)
local signalTable   = select(3, ...)
local myHandle      = select(4, ...)

local VERSION = '0.0.1'
-- State shared by every copy of the plugin grandMA3 has loaded. It outlives a deleted plugin, so whether
-- the plugin runs is told by its loop ticking (OME.tickTime), never by a flag alone.
local OME = _G.OpenMidiEncoders or {}
_G.OpenMidiEncoders = OME
local THIS_COPY = {}             -- a new table each time grandMA3 loads this code (import, show load)

local TICK = 0.03                -- s
local HEARTBEAT = 1.0            -- s: the report is sent at least this often
local APP_TIMEOUT = 3.0          -- s without anything in the inbox = the app is not running
local REPORT_FADERS = { 201, 210 }
local SPECIALS = { 1, 2, 5 }     -- XFade1, XFade2 (master faders), Grand master

local function now() return Time and Time() or os.clock() end

local function libDir()
  local lib = GetPath(Enums.PathType.Library) or GetPath('library')
  return (lib or 'C:/ProgramData/MALightingTechnology/gma3_library'):gsub('\\', '/') .. '/OpenMidiEncoders'
end

-- 1-based child indices from Root(), as the agent walks MA's object tree for LED colours
local function indexPath(o)
  local t, r, guard = {}, Root(), 0
  while o and guard < 24 do
    if o == r then return table.concat(t, '.') end
    table.insert(t, 1, o:Index())
    o = o:Parent()
    guard = guard + 1
  end
  return ''
end

-- ---------------------------------------------------------------------------------------------
local function fixMaKeys()
  local keys = Root().VirtualKeys
  for _, v in ipairs(keys:Children()) do
    if v:Get('Code', Enums.Roles.Display) == 'MA1' then return 0 end
  end
  local n = 0
  for _, v in ipairs(keys:Children()) do
    for _, f in ipairs(v:Children()) do
      if f:Get('Modifier', Enums.Roles.Display) == 'MA1' then f:Set('Modifier', 'MA2'); n = n + 1 end
    end
  end
  return n
end

-- ---------------------------------------------------------------------------------------------
local specialCache, specialTime = {}, -10
local function special(n)
  if now() - specialTime > 1 then
    specialTime = now()
    for _, k in ipairs(SPECIALS) do
      local l = ObjectList('SpecialExecutor ' .. k)
      specialCache[k] = l and l[1] or nil
    end
  end
  if specialCache[n] == nil then
    local l = ObjectList('SpecialExecutor ' .. n)
    specialCache[n] = l and l[1] or nil
  end
  return specialCache[n]
end

local function permille(handle)
  if not handle then return '-' end
  local ok, v = pcall(function() return handle:GetFader({}) end)
  if not ok or type(v) ~= 'number' then return '-' end
  return tostring(math.floor(v * 10 + 0.5))
end

-- Executors whose fader / X key shows another page's executor (Fix): GetExecutor gives the one that is really there.
-- Reported only where it is not the current page's own executor, as 201>path,...
local FIX_EXECUTORS = { 201, 202, 203, 204, 205, 206, 207, 208, 209, 210,
  291, 292, 293, 294, 295, 296, 297, 298, 191, 192, 193, 194, 195, 196, 197, 198 }
local function fixed(pgPath)
  local out = {}
  for _, e in ipairs(FIX_EXECUTORS) do
    local ok, ex = pcall(GetExecutor, e)
    if ok and ex then
      local p = indexPath(ex)
      if p ~= '' and p ~= pgPath .. '.' .. (e - 100) then out[#out + 1] = e .. '>' .. p end
    end
  end
  return table.concat(out, ',')
end

-- The encoder bar as grandMA3 shows it: the feature groups the patch uses (as tabs), the active one, the active
-- feature, the layer group (0 Values and Timings, 1 Phaser Overall, 2 Phaser Steps), the layer, and the attributes on
-- the encoders for the first selected fixture with their programmer values.
local function clean(s) return (tostring(s or ''):gsub('[;,:/=|]', ' ')) end
local groupsCache, groupsKey, groupsTime = '', nil, -10
local function usedGroups(attrs, fgs)
  local n = 0
  while n < 5000 and GetSubfixture(n) do n = n + 1 end
  local key = n .. ':' .. #attrs
  if key == groupsKey and now() - groupsTime < 5 then return groupsCache end
  local used = {}
  for i, a in ipairs(attrs) do
    local f = a.Feature
    local g = type(f) == 'userdata' and f:Parent() or nil
    local gi = g and g:Index()
    if gi and not used[gi] then
      for s = 0, n - 1 do
        local ok, ui = pcall(GetUIChannelIndex, s, i - 1)
        if ok and ui then used[gi] = true; break end
      end
    end
  end
  local out = {}
  for i, g in ipairs(fgs) do if used[i] then out[#out + 1] = i .. ':' .. clean(g.name) end end
  groupsCache, groupsKey, groupsTime = table.concat(out, '/'), key, now()
  return groupsCache
end
local function encoderBar()
  local ad = Root().ShowData.LivePatch.AttributeDefinitions
  local attrs, fgs = ad.Attributes:Children(), ad.FeatureGroups:Children()
  local groups = usedGroups(attrs, fgs)
  local active, feature, enc = 0, '', {}
  local bankNo, pageNo, pages = 0, 0, 0
  local sel = SelectionFirst and SelectionFirst()
  local function value(attrIndex)   -- programmer value of attribute (0-based index) for the first selected fixture
    if not sel or not attrIndex then return '' end
    local ok, ui = pcall(GetUIChannelIndex, sel, attrIndex)
    if not ok or not ui then return '' end
    local okP, ph = pcall(GetProgPhaser, ui, false)
    local v = okP and ph and ph[1] and ph[1].absolute
    return type(v) == 'number' and string.format('%.1f', v) or ''
  end
  local okA, a = pcall(GetSelectedAttribute)
  local f = okA and a and a.Feature or nil
  if type(f) == 'userdata' then
    feature = clean(f.name)
    local g = f:Parent()
    active = g and g:Index() or 0
    -- grandMA3's encoder bank for this feature group (user profile: EncoderBarPool > EncoderBar > EncoderBank > pages),
    -- its pages (e.g. "Gobo 1 of 2"), the page holding the selected attribute, and that page's encoders 1..4
    local bank
    for _, c in ipairs(CurrentProfile():Children()) do
      local okc, cls = pcall(function() return c:GetClass() end)
      if okc and cls == 'EncoderBarPool' and c:Children()[1] then
        for _, b in ipairs(c:Children()[1]:Children()) do
          if g and b.name == g.name then bank = b; bankNo = b:Index() end
        end
      end
    end
    local list = bank and bank:Children() or {}
    pages = #list
    local function attrOf(e)   -- "Attribute 22 'Gobo1'" -> 'Gobo1'
      return tostring(e:Get('InnerObject', Enums.Roles.Display) or ''):match("'(.*)'$")
    end
    for pi, pg in ipairs(list) do
      for _, e in ipairs(pg:Children()) do if attrOf(e) == a.name then pageNo = pi end end
    end
    if pages > 0 then
      if pageNo == 0 then pageNo = 1 end
      for i, e in ipairs(list[pageNo]:Children()) do
        if i > 4 then break end
        local name = attrOf(e)
        local idx = name and GetAttributeIndex(name)
        local at = idx and attrs[idx + 1]
        enc[#enc + 1] = at and (clean(at.Pretty ~= '' and at.Pretty or at.name) .. ':' .. value(idx)) or ':'
      end
    elseif sel then   -- no bank (older profiles): the feature's attributes the selection has
      local fname = a:Get('Feature', Enums.Roles.Display)
      for i, at in ipairs(attrs) do
        if at:Get('Feature', Enums.Roles.Display) == fname then
          local ok, ui = pcall(GetUIChannelIndex, sel, i - 1)
          if ok and ui then
            enc[#enc + 1] = clean(at.Pretty ~= '' and at.Pretty or at.name) .. ':' .. value(i - 1)
            if #enc >= 4 then break end
          end
        end
      end
    end
  end
  local p = CurrentProfile()
  local lg = p and p:Get('ProgrammingLayerGroup', Enums.Roles.Default) or 0
  if type(lg) ~= 'number' then lg = ({ Values = 0, Phaser = 1, Steps = 2 })[tostring(lg)] or 0 end
  return string.format('fg=%s;fa=%d;ft=%s;lg=%d;ly=%s;en=%s;eb=%d;ep=%d/%d', groups, active, feature, lg,
    clean(p and p.ProgrammingLayer or ''), table.concat(enc, '/'), bankNo, pageNo, pages)
end

local page, pagePath, specialsPath = nil, '', ''
local function report()
  local pg = CurrentExecPage()
  if pg ~= page then page = pg; pagePath = pg and indexPath(pg) or '' end
  local f = {}
  for e = REPORT_FADERS[1], REPORT_FADERS[2] do
    local ok, ex = pcall(GetExecutor, e)
    f[#f + 1] = permille(ok and ex or nil)
  end
  local m = {}
  for _, n in ipairs(SPECIALS) do m[#m + 1] = n .. ':' .. permille(special(n)) end
  if specialsPath == '' and special(1) then specialsPath = indexPath(special(1):Parent()) end
  local text = (CmdObj() and CmdObj().CmdText or ''):match('^%s*(.-)%s*$')
  local word = text:match('^(%a+)') or (text ~= '' and '?' or '')
  local okB, bar = pcall(encoderBar)
  return string.format('s;v=%s;pg=%s;se=%s;f=%s;m=%s;c=%s;fx=%s;%s', VERSION, pagePath, specialsPath,
    table.concat(f, ','), table.concat(m, ','), word, fixed(pagePath), okB and bar or 'fg=')
end

local reportPath, seq = nil, 0
local function send(line)
  reportPath = reportPath or libDir() .. '/report.txt'
  local file = io.open(reportPath, 'w')
  if not file then return end
  seq = seq + 1
  file:write(line, ';n=', tostring(seq), '\n')   -- the count makes every report new; the newline ends it
  file:close()
end

local function appRunning()
  return OME.appTime ~= nil and now() - OME.appTime < APP_TIMEOUT
end

-- ---------------------------------------------------------------------------------------------
local function clamp(v) return math.max(0, math.min(100, v)) end

local function handle(line)
  if line == 'ping' then return end
  if line == 'lock' then
    Keyboard(1, 'press', 'Pause')
    Keyboard(1, 'release', 'Pause')
    return
  end
  -- the encoder bar: a feature group tab, a layer group, a layer
  local fgNo = line:match('^fg%s+(%d+)$')
  if fgNo then Cmd('FeatureGroup ' .. fgNo); return end
  -- an encoder page of the active feature group's bank ("Gobo 2 of 2"), as grandMA3's own page cell does it
  local bank, pg = line:match('^ep%s+(%d+)%s+(%d+)$')
  if bank then Cmd('Select EncoderBank ' .. bank .. '.' .. pg); return end
  local lgNo = line:match('^lg%s+([012])$')
  if lgNo then CurrentProfile().ProgrammingLayerGroup = tonumber(lgNo); return end
  local layer = line:match('^ly%s+(%a+)$')
  if layer then
    if Enums.ProgrammingLayer and Enums.ProgrammingLayer[layer] then CurrentProfile().ProgrammingLayer = layer end
    return
  end
  local key, exec = line:match('^(%a+)%s+(%d+)$')
  if key == 'press' or key == 'unpress' then
    local ok, ex = pcall(GetExecutor, tonumber(exec))
    if ok and ex and ex.Object then   -- an empty executor: nothing, as on a console
      Cmd((key == 'press' and 'Press' or 'Unpress') .. ' Executor ' .. exec)
    end
    return
  end
  local cmd, a, b = line:match('^(%S+)%s+(%S+)%s+(%S+)')
  local n, v = tonumber(a), tonumber(b)
  if not (n and v) then return end
  if cmd == 'f' then
    local ok, ex = pcall(GetExecutor, n)
    if ok and ex then ex:SetFader({ value = clamp(v) }) end
  elseif cmd == 'sf' then
    local h = special(n)
    if h then h:SetFader({ value = clamp(v) }) end
  end
end

local function readInbox()
  local dir = libDir()
  local inbox, work = dir .. '/inbox.txt', dir .. '/inbox.work'
  local probe = io.open(inbox, 'r')
  if not probe then return end
  probe:close()
  if not os.rename(inbox, work) then return end   -- the app is writing it: next tick
  local file = io.open(work, 'r')
  if not file then return end
  local text = file:read('*a')
  file:close()
  os.remove(work)
  OME.appTime = now()
  for line in text:gmatch('[^\r\n]+') do
    local ok, e = pcall(handle, line)
    if not ok then ErrPrintf('[OpenMidiEncoders] %s: %s', line, tostring(e)) end
  end
end

-- ---------------------------------------------------------------------------------------------
local lastLine, lastSent = '', -10
local function tick(gen)
  if OME.gen ~= gen then return end
  OME.tickTime = now()
  local ok, e = pcall(readInbox)
  if not ok then ErrPrintf('[OpenMidiEncoders] inbox: %s', tostring(e)) end
  local ok2, line = pcall(report)
  if not ok2 then ErrPrintf('[OpenMidiEncoders] report: %s', tostring(line)); return end
  if appRunning() and (line ~= lastLine or now() - lastSent >= HEARTBEAT) then
    send(line)
    lastLine, lastSent = line, now()
  end
end

function OME.Start()
  OME.gen = (OME.gen or 0) + 1
  local gen = OME.gen
  OME.running, OME.copy, OME.tickTime = true, THIS_COPY, now()
  lastLine, lastSent, page, specialsPath, specialTime, reportPath = '', -10, nil, '', -10, nil
  local fixed = fixMaKeys()
  if fixed > 0 then
    Printf('[OpenMidiEncoders] MA key fix: %d key functions now use MA2 (this station has no MA1 key)', fixed)
  end
  Timer(function() tick(gen) end, TICK, 0)
  Printf('[OpenMidiEncoders] plugin v%s running', VERSION)
end

function OME.Stop()
  OME.gen = (OME.gen or 0) + 1
  OME.running = false
  Printf('[OpenMidiEncoders] plugin stopped')
end

-- is a loop ticking? (a deleted copy's loop is gone, though the shared state still says "running")
local function alive()
  return OME.running and OME.tickTime ~= nil and now() - OME.tickTime < 0.5
end

local function status()
  local on = alive()
  return string.format('OpenMidiEncoders plugin v%s %s - app %s', VERSION, on and 'running' or 'stopped',
    on and appRunning() and 'connected' or 'not connected (start the OpenMidiEncoders app)')
end

local function Main(display, argument)
  local a = (argument or ''):lower()
  if a == 'stop' then OME.Stop(); return end
  if a == 'status' then Printf(status()); return end
  -- start this copy unless it already runs: after a delete and import the old copy's state remains
  if a == 'start' or a == 'restart' or OME.copy ~= THIS_COPY or not alive() then OME.Start() end
  if a == '' then Printf(status()) end
end

local function Cleanup() end

return Main, Cleanup
