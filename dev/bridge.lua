local base = (debug.getinfo(1, 'S').source:match('^@(.*[/\\])'))
local cmdf, outf = base..'cmd.lua', base..'out.txt'
_G.OME_BRIDGE_GEN = (_G.OME_BRIDGE_GEN or 0) + 1
local myGen = _G.OME_BRIDGE_GEN
local function poll()
  if _G.OME_BRIDGE_GEN ~= myGen then return end
  local f = io.open(cmdf, 'r')
  if not f then return end
  local code = f:read('*a'); f:close(); os.remove(cmdf)
  local buf = {}
  _G.P = function(...) local t = {} for i = 1, select('#', ...) do t[#t+1] = tostring((select(i, ...))) end buf[#buf+1] = table.concat(t, '\t') end
  local fn, err = load(code, 'cmd', 't')
  local ok, res
  if fn then ok, res = xpcall(fn, debug.traceback) else ok, res = false, err end
  buf[#buf+1] = (ok and '#OK ' or '#ERR ')..tostring(res)
  local o = io.open(outf..'.tmp', 'w'); o:write(table.concat(buf, '\n')); o:close()
  os.remove(outf); os.rename(outf..'.tmp', outf)
end
Timer(function() local ok, e = pcall(poll); if not ok then local o = io.open(outf, 'w'); if o then o:write('#BRIDGE ERR '..tostring(e)); o:close() end end end, 0.1, 0)
Printf('OpenMidiEncoders dev bridge started gen '..myGen)
