-- Снять Loop source у MIDI-айтемов проекта A.proj и сохранить. С ним айтем на самом конце уходит на второй круг
-- и играет первую ноту заново: щелчок на тихой концовке («Против» 01.01.2027: +25 dB за 1.6 с до конца).
if reaper.GetPlayState() ~= 0 then error("идёт проигрывание") end
if reaper.IsProjectDirty(0) ~= 0 then error("в проекте несохранённые правки") end
local n, m = 0, 0
reaper.Undo_BeginBlock()
for i = 0, reaper.CountMediaItems(0) - 1 do
  local it = reaper.GetMediaItem(0, i)
  local tk = reaper.GetActiveTake(it)
  if tk and reaper.TakeIsMIDI(tk) then
    m = m + 1
    if reaper.GetMediaItemInfo_Value(it, "B_LOOPSRC") ~= 0 then
      reaper.SetMediaItemInfo_Value(it, "B_LOOPSRC", 0); n = n + 1
    end
  end
end
reaper.Undo_EndBlock("reaper-song noloop", -1)
if n > 0 then reaper.Main_SaveProject(0, false) end
out("loop снят у " .. n .. " из " .. m, "dirty", reaper.IsProjectDirty(0), (select(2, reaper.EnumProjects(-1))))
