local function dump(t) local o = {} for k, v in pairs(t) do if k ~= '' then o[#o+1] = string.format('"%s":%d', k, v) end end table.sort(o) return '{' .. table.concat(o, ',') .. '}' end
P('{"version":"' .. Version() .. '","VirtualKeyCode":' .. dump(Enums.VirtualKeyCode) .. ',"EncoderType":' .. dump(Enums.EncoderType) .. '}')
