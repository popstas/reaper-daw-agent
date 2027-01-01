-- Копия projcopy.sh становится основным проектом: A = {proj, suffix}. Прежний основной - <имя>.rpp.before<суффикс>, существующий
-- не перезаписывается. Вкладка с копией должна быть выбрана и сохранена; открывается основной.
local _, path = reaper.EnumProjects(-1)
if reaper.IsProjectDirty(0) == 1 then error("в проекте несохранённые правки: " .. path) end
if reaper.GetPlayState() ~= 0 then error("REAPER играет, пользователь слушает") end
local tail = A.suffix .. ".rpp"
if path:sub(-#tail) ~= tail then error("открыта не копия «" .. A.suffix .. "»: " .. path) end
local main = path:sub(1, #path - #tail) .. ".rpp"
local bak = main .. ".before" .. A.suffix:gsub("^[%s%-]+", "-")
if not reaper.file_exists(main) then error("нет основного " .. main) end
if reaper.file_exists(bak) then error("уже есть " .. bak) end
local function read(p) local f = assert(io.open(p, "rb")); local s = f:read("a"); f:close(); return s end
local function write(p, s) local f = assert(io.open(p, "wb")); f:write(s); f:close(); if read(p) ~= s then error("не записалось: " .. p) end end
write(bak, read(main)); write(main, read(path))
reaper.Main_openProject("noprompt:" .. main)
local _, now = reaper.EnumProjects(-1)
if now ~= main then error("открылся " .. now) end
assert(os.remove(path))
out("main", main); out("backup", bak)
