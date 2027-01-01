-- Тело piano.sh: A = {track, fx, ref, vol, notes = {{t0, t1, нота, громкость}, ...}} во времени файла дубля трека ref.
-- Трек A.track создаётся с VSTi A.fx, если его нет; прежние MIDI-айтемы на нём заменяются, цепочка и фейдер остаются.
-- A.zones = {{файл, нижняя нота, верхняя}, ...} - вместо одного VSTi по ReaSamplOmatic5000 на зону, нижняя нота без сдвига тона;
-- A.chain = {{JSFX, параметры с нулевого...}, ...} - обработка после них.
local function sampler(tr, z)
  local i = reaper.TrackFX_AddByName(tr, "ReaSamplOmatic5000 (Cockos)", false, -1000 - reaper.TrackFX_GetCount(tr))
  if i < 0 then error("нет ReaSamplOmatic5000") end
  if not reaper.file_exists(z[1]) then error("нет сэмпла " .. z[1]) end
  reaper.TrackFX_SetNamedConfigParm(tr, i, "FILE0", z[1])
  reaper.TrackFX_SetNamedConfigParm(tr, i, "DONE", "")
  reaper.TrackFX_SetNamedConfigParm(tr, i, "MODE", "2")
  -- громкость нажатия: по умолчанию сэмплер её не слышит (0 dB на самом слабом), 0.5 - это 0 dB
  local set = {["Gain for minimum velocity"] = 0.5 * 10 ^ (-30 / 20), ["Note range start"] = z[2] / 127, ["Note range end"] = z[3] / 127, ["Pitch for start note"] = 0.5,
    ["Pitch for end note"] = 0.5 + (z[3] - z[2]) / 160, ["Obey note-offs"] = 1, ["Attack"] = 0, ["Release"] = 0.03}
  for name, v in pairs(set) do
    local hit
    for k = 0, reaper.TrackFX_GetNumParams(tr, i) - 1 do
      if select(2, reaper.TrackFX_GetParamName(tr, i, k, "")) == name then reaper.TrackFX_SetParamNormalized(tr, i, k, v); hit = true; break end
    end
    if not hit then error("ReaSamplOmatic5000: нет параметра " .. name) end
  end
end
if reaper.IsProjectDirty(0) == 1 then error("в проекте несохранённые правки, сначала сохранить") end
local _, path = reaper.EnumProjects(-1); out("project", path)
local off = 0
if not A.timeline then
  local ref = track(A.ref)
  local it0 = reaper.GetTrackMediaItem(ref, 0)
  local tk0 = it0 and reaper.GetActiveTake(it0)
  if not tk0 then error("нет айтема на " .. A.ref) end
  if reaper.CountTrackMediaItems(ref) > 1 then error(A.ref .. ": несколько айтемов, нужны timeline.py и --timeline") end
  off = reaper.GetMediaItemInfo_Value(it0, "D_POSITION") - reaper.GetMediaItemTakeInfo_Value(tk0, "D_STARTOFFS")
end
reaper.Undo_BeginBlock()
local ok, err = pcall(function()
  local has, tr = pcall(track, A.track)
  if not has then
    local n = reaper.CountTracks(0)
    reaper.InsertTrackAtIndex(n, true); tr = reaper.GetTrack(0, n)
    reaper.GetSetMediaTrackInfo_String(tr, "P_NAME", A.track, true)
    if A.zones then
      for _, z in ipairs(A.zones) do sampler(tr, z) end
      for _, c in ipairs(A.chain) do
        local i = reaper.TrackFX_AddByName(tr, "JS:" .. c[1], false, -1000 - reaper.TrackFX_GetCount(tr))
        if i < 0 then error("нет JSFX " .. c[1]) end
        for k = 2, #c do reaper.TrackFX_SetParam(tr, i, k - 2, c[k]) end
      end
      out("track", A.track, "ReaSamplOmatic5000, зон " .. #A.zones)
    else
      local fxi = reaper.TrackFX_AddByName(tr, A.fx, false, -1)
      if fxi < 0 then error("нет инструмента " .. A.fx) end
      out("track", A.track, (select(2, reaper.TrackFX_GetFXName(tr, fxi, ""))))
    end
    reaper.SetMediaTrackInfo_Value(tr, "D_VOL", 10 ^ (A.vol / 20))
  end
  for k = reaper.CountTrackMediaItems(tr) - 1, 0, -1 do
    local it = reaper.GetTrackMediaItem(tr, k)
    local tk = reaper.GetActiveTake(it)
    if tk and reaper.TakeIsMIDI(tk) then reaper.DeleteTrackMediaItem(tr, it) else error("на треке " .. A.track .. " есть аудио") end
  end
  local a, z = math.huge, 0
  for _, n in ipairs(A.notes) do a = math.min(a, n[1]); z = math.max(z, n[2]) end
  local it = reaper.CreateNewMIDIItemInProj(tr, a + off, z + off, false)
  reaper.SetMediaItemInfo_Value(it, "B_LOOPSRC", 0)   -- иначе в самом конце айтема первая нота звучит ещё раз
  local tk = reaper.GetActiveTake(it)
  reaper.GetSetMediaItemTakeInfo_String(tk, "P_NAME", A.track, true)
  reaper.MIDI_DisableSort(tk)
  for _, n in ipairs(A.notes) do
    reaper.MIDI_InsertNote(tk, false, false, reaper.MIDI_GetPPQPosFromProjTime(tk, n[1] + off), reaper.MIDI_GetPPQPosFromProjTime(tk, n[2] + off), 0, n[3], n[4], true)
  end
  reaper.MIDI_Sort(tk)
  local _, cnt = reaper.MIDI_CountEvts(tk)
  if cnt ~= #A.notes then error("вставлено нот " .. cnt .. " из " .. #A.notes) end
  out("notes", cnt, string.format("%.2f-%.2f", a + off, z + off))
end)
reaper.Undo_EndBlock("reaper-song piano", -1)
if not ok then
  if reaper.Undo_CanUndo2(0) == "reaper-song piano" then reaper.Undo_DoUndo2(0) end
  error("не применено: " .. tostring(err))
end
reaper.UpdateArrange(); reaper.Main_SaveProject(0, false)
out("saved, dirty", reaper.IsProjectDirty(0))
