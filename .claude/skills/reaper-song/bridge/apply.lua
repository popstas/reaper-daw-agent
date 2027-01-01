-- Тело apply.sh: таблицу A собирает apply.sh перед этим кодом.
-- Выбирает вкладку по части пути, применяет правки одним undo-шагом, сохраняет проект.
local proj, path
local i = 0
while true do
  local p, f = reaper.EnumProjects(i)
  if not p then break end
  if f:find(A.proj, 1, true) then
    if proj then error("под «" .. A.proj .. "» несколько вкладок") end
    proj, path = p, f
  end
  i = i + 1
end
if not proj then error("нет открытой вкладки с «" .. A.proj .. "»") end
reaper.SelectProjectInstance(proj)
if reaper.IsProjectDirty(0) == 1 then error("в проекте несохранённые правки, сначала сохранить: " .. path) end
out("project", path)

reaper.Undo_BeginBlock()
local function addfx(a)
  -- a = {трек, имя для TrackFX_AddByName ("JS:guitar/chorus"), после какого FX (подстрока) или nil}
  local tr = track(a[1])
  local idx = reaper.TrackFX_AddByName(tr, a[2], false, -1)
  if idx < 0 then error("FX не найден: " .. a[2]) end
  if a[3] then
    local _, after = fx(tr, a[3])
    if after + 1 ~= idx then reaper.TrackFX_CopyToTrack(tr, idx, tr, after + 1, true); idx = after + 1 end
  end
  local _, nm = reaper.TrackFX_GetFXName(tr, idx, "")
  out("addfx", a[1], nm, "позиция " .. (idx + 1))
  return tr, idx
end
local function copyfx(a)
  -- a = {трек-приёмник, трек-источник, FX источника (подстрока), после какого FX приёмника или nil - в конец}
  local dst = track(a[1])
  local src, si = fx(a[2], a[3])
  local idx = reaper.TrackFX_GetCount(dst)
  if a[4] then local _, after = fx(dst, a[4]); idx = after + 1 end
  reaper.TrackFX_CopyToTrack(src, si, dst, idx, false)
  local _, nm = reaper.TrackFX_GetFXName(dst, idx, "")
  out("copyfx", a[1], nm, "из " .. a[2], "позиция " .. (idx + 1))
end
local function volenv(tr)
  -- огибающая Volume (после цепочки); новой нет в треке - добавить блоком в состояние трека
  local e = reaper.GetTrackEnvelopeByName(tr, "Volume")
  if e then return e end
  local _, ch = reaper.GetTrackStateChunk(tr, "", false)
  local block = "<VOLENV2\nACT 1 -1\nVIS 1 1 1\nLANEHEIGHT 0 0\nARM 0\nDEFSHAPE 0 -1 -1\nPT 0 1 0\n>\n"
  local at = ch:find("\n<FXCHAIN") or ch:find("\n<ITEM") or ch:find("\n>%s*$")
  if not reaper.SetTrackStateChunk(tr, ch:sub(1, at) .. block .. ch:sub(at + 1), false) then error("огибающая не создана") end
  return reaper.GetTrackEnvelopeByName(tr, "Volume") or error("огибающей Volume нет после создания")
end
local function env(v)
  -- v = {трек, от, до, dB}
  if v[3] <= v[2] then error("участок пустой: " .. v[2] .. "-" .. v[3]) end
  local e, ramp = volenv(track(v[1])), 0.15
  local mode = reaper.GetEnvelopeScalingMode(e)
  local function at(t) local _, x = reaper.Envelope_Evaluate(e, t, 48000, 1); return reaper.ScaleFromEnvelopeMode(mode, x) end
  local t0, t1 = math.max(0, v[2] - ramp), v[3] + ramp
  local before, after, was = at(t0), at(t1), at((v[2] + v[3]) / 2)
  reaper.DeleteEnvelopePointRange(e, t0 - 1e-6, t1 + 1e-6)
  local function pt(t, x) reaper.InsertEnvelopePoint(e, t, reaper.ScaleToEnvelopeMode(mode, x), 0, 0, false, true) end
  if v[2] > t0 then pt(t0, before) end
  pt(v[2], 10 ^ (v[4] / 20)); pt(v[3], 10 ^ (v[4] / 20)); pt(t1, after)
  reaper.Envelope_SortPoints(e)
  out("env", v[1], string.format("%d:%04.1f-%d:%04.1f", math.floor(v[2] / 60), v[2] % 60, math.floor(v[3] / 60), v[3] % 60),
    string.format("%.1f -> %.1f dB", db(was), db(at((v[2] + v[3]) / 2))), string.format("до %.1f, после %.1f", db(at(t0)), db(at(t1))))
end
local ok, err = pcall(function()
  for _, a in ipairs(A.addfx or {}) do addfx(a) end
  for _, a in ipairs(A.copyfx or {}) do copyfx(a) end
  for _, s in ipairs(A.set) do
    local tr, k = fx(s[1], s[2])
    local p = tonumber(s[3]) or param(tr, k, s[3])
    local _, was = reaper.TrackFX_GetFormattedParamValue(tr, k, p, "")
    reaper.TrackFX_SetParam(tr, k, p, s[4])
    local _, nm = reaper.TrackFX_GetFXName(tr, k, "")
    local _, pn = reaper.TrackFX_GetParamName(tr, k, p, "")
    local _, now = reaper.TrackFX_GetFormattedParamValue(tr, k, p, "")
    out("set", s[1], nm, p .. " " .. pn, was .. " -> " .. now)
  end
  for _, v in ipairs(A.vol) do
    local tr = track(v[1])
    local was = db(reaper.GetMediaTrackInfo_Value(tr, "D_VOL"))
    reaper.SetMediaTrackInfo_Value(tr, "D_VOL", 10 ^ (v[2] / 20))
    out("vol", v[1], string.format("%.1f -> %.1f dB", was, v[2]))
  end
  for _, m in ipairs(A.mute or {}) do
    local tr = track(m[1])
    local was = reaper.GetMediaTrackInfo_Value(tr, "B_MUTE")
    reaper.SetMediaTrackInfo_Value(tr, "B_MUTE", m[2])
    out("mute", m[1], string.format("%d -> %d", was, m[2]))
  end
  for _, v in ipairs(A.env or {}) do env(v) end
  for _, v in ipairs(A.itemvol) do
    local tr = track(v[1])
    for k = 0, reaper.CountTrackMediaItems(tr) - 1 do
      local it = reaper.GetTrackMediaItem(tr, k)
      local was = db(reaper.GetMediaItemInfo_Value(it, "D_VOL"))
      reaper.SetMediaItemInfo_Value(it, "D_VOL", 10 ^ (v[2] / 20))
      out("itemvol", v[1], "айтем " .. (k + 1), string.format("%.1f -> %.1f dB", was, v[2]))
    end
  end
end)
reaper.Undo_EndBlock("reaper-song apply", -1)
if not ok then
  -- пустой блок undo-шага не создаёт: откатывать только свой, иначе уйдёт правка пользователя
  if reaper.Undo_CanUndo2(0) == "reaper-song apply" then reaper.Undo_DoUndo2(0) end
  error("не применено: " .. tostring(err))
end
reaper.UpdateArrange()
reaper.Main_SaveProject(0, false)
out("saved, dirty", reaper.IsProjectDirty(0))
