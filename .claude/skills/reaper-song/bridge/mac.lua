-- Запуск задания macrender.sh в отдельном экземпляре REAPER на маке: REAPER ... проект.rpp mac.lua.
-- Выполняет code.lua из той же папки теми же помощниками, что мост (bridge.lua), ответ - в result.txt, потом выходит.
local dir = debug.getinfo(1, "S").source:match("^@(.*/)")
io.open(dir .. "started", "w"):close() -- проект открыт: до этого момента - запуск REAPER
BRIDGE_LIB = true
local run = dofile(dir .. "bridge.lua")
local f = assert(io.open(dir .. "code.lua", "rb")); local code = f:read("a"); f:close()
local res = run(code)
local w = assert(io.open(dir .. "result.tmp", "wb")); w:write(res); w:close()
os.rename(dir .. "result.tmp", dir .. "result.txt")
-- возврат скорости REAPER применяет в следующем цикле: подождать и сохранить, иначе выход спросит про сохранение
local n = 0
local function quit()
  n = n + 1
  if n < 15 then reaper.defer(quit) return end
  local _, path = reaper.EnumProjects(-1)
  if path ~= "" then reaper.Main_SaveProject(0, false) end
  reaper.Main_OnCommand(40004, 0)
end
quit()
