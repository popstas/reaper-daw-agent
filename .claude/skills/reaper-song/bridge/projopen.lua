-- Открыть проект в текущей вкладке: A = {rel} - путь от папки проектов. Отказ, если вкладка не сохранена или играет.
-- Уже открытый проект просто выбирается. Новая вкладка не создаётся: REAPER на ней виснет на диалоге.
local path = A.root .. "\\" .. A.rel
if not reaper.file_exists(path) then error("нет файла " .. path) end
local i, hit = 0, false
while true do
  local p, f = reaper.EnumProjects(i)
  if not p then break end
  if f:lower() == path:lower() then reaper.SelectProjectInstance(p); hit = true; break end
  i = i + 1
end
if not hit then
  if reaper.GetPlayState() ~= 0 then error("REAPER играет, пользователь слушает") end
  -- копия projcopy.sh сделана сессией, а не пользователем: сохранить её с любыми правками, ничего не теряется
  local _, cur = reaper.EnumProjects(-1)
  if reaper.IsProjectDirty(0) == 1 and cur:sub(-#" - инструменты.rpp") == " - инструменты.rpp" then
    out("saved copy", cur, "undo: " .. tostring(reaper.Undo_CanUndo2(0))); reaper.Main_SaveProject(0, false)
  end
  if reaper.IsProjectDirty(0) == 1 then error("в текущей вкладке несохранённые правки: " .. select(2, reaper.EnumProjects(-1))) end
  reaper.Main_openProject("noprompt:" .. path)
end
local _, now = reaper.EnumProjects(-1)
if now:lower() ~= path:lower() then error("открылся " .. now) end
out("open", now, "dirty", reaper.IsProjectDirty(0), "playrate", reaper.Master_GetPlayRate(0))
