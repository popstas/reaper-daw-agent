-- Копия текущего проекта рядом с оригиналом, открытая в этой же вкладке: A = {proj, suffix}.
-- Скорость воспроизведения в копии 1x. Оригинал остаётся на диске нетронутым. Существующая копия не перезаписывается.
local _, path = reaper.EnumProjects(-1)
if reaper.IsProjectDirty(0) == 1 then error("в проекте несохранённые правки: " .. path) end
local dest = path:gsub("%.[rR][pP][pP]$", "") .. A.suffix .. ".rpp"
if reaper.file_exists(dest) then error("копия уже есть: " .. dest) end
local f = assert(io.open(path, "rb")); local s = f:read("a"); f:close()
s = s:gsub("(\n  PLAYRATE )[%d%.]+", "%11", 1)
f = assert(io.open(dest, "wb")); f:write(s); f:close()
reaper.Main_openProject("noprompt:" .. dest)
out("copy", (select(2, reaper.EnumProjects(-1))))
