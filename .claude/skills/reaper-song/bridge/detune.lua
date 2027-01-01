-- Подстроить инструменты под гитару: A.proj (вкладка уже выбрана select.lua), A.cents.
-- RS5k (бас, орган) - высота зоны, её ставит piano.sh: зона из трёх нот, ход параметра 160 полутонов. 4Front не слушает
-- pitch bend, поэтому у пианино - ReaPitch сразу после него. Повторный вызов ставит новое значение, а не складывает.
if reaper.GetPlayState() ~= 0 then error("идёт проигрывание") end
if reaper.IsProjectDirty(0) ~= 0 then error("в проекте несохранённые правки") end
if math.abs(A.cents) > 60 then error("сдвиг больше 60 центов: проверить каподастр и тональность") end
local function setn(tr, i, want)
  local hit = 0
  for k = 0, reaper.TrackFX_GetNumParams(tr, i) - 1 do
    local _, pn = reaper.TrackFX_GetParamName(tr, i, k, "")
    for name, v in pairs(want) do
      if pn:find(name, 1, true) then
        reaper.TrackFX_SetParamNormalized(tr, i, k, v); hit = hit + 1
        if math.abs(reaper.TrackFX_GetParamNormalized(tr, i, k) - v) > 1e-4 then error("не встал " .. pn) end
      end
    end
  end
  return hit
end
reaper.Undo_BeginBlock()
local ok, err = pcall(function()
  local total = 0
  for t = 0, reaper.CountTracks(0) - 1 do
    local tr = reaper.GetTrack(0, t); local _, name = reaper.GetTrackName(tr); local front, zones = nil, 0
    for i = reaper.TrackFX_GetCount(tr) - 1, 0, -1 do
      local _, n = reaper.TrackFX_GetFXName(tr, i, "")
      if n:find("4Front") then front = i end
      if n:find("RS5K") or n:find("ReaSamplOmatic") then
        local c = A.cents / 16000
        if setn(tr, i, {["Pitch for start note"] = 0.5 + c, ["Pitch for end note"] = 0.5 + 2 / 160 + c}) ~= 2 then error("нет высоты у " .. n) end
        zones = zones + 1
      end
    end
    if front then
      local i = reaper.TrackFX_AddByName(tr, "ReaPitch (Cockos)", false, 0)
      if i < 0 then i = reaper.TrackFX_AddByName(tr, "ReaPitch (Cockos)", false, -1000 - (front + 1)) end
      if i < 0 then error("нет ReaPitch") end
      if setn(tr, i, {["Shift (cents)"] = 0.5 + A.cents / 400}) ~= 1 then error("у ReaPitch нет «Shift (cents)»") end
    end
    if front or zones > 0 then total = total + 1; out(name, front and "ReaPitch" or ("зон " .. zones), A.cents .. " центов") end
  end
  if total == 0 then error("нет ни пианино, ни сэмплеров") end
end)
reaper.Undo_EndBlock("reaper-song detune", -1)
if not ok then
  if reaper.Undo_CanUndo2(0) == "reaper-song detune" then reaper.Undo_DoUndo2(0) end
  error("не применено: " .. tostring(err))
end
reaper.Main_SaveProject(0, false)
out("saved, dirty", reaper.IsProjectDirty(0))
