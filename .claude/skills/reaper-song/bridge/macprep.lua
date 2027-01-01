-- Подготовка одноразовой копии проекта на маке: подключается macrender.py после temp.lua и перед render.lua / stems.lua.
-- P = {out, freeze = {{index, point, wav}}, files = {[путь на nb] = путь на маке}, sounding = {[index] = true}}
local len = reaper.GetProjectLength(0)

-- плагины, которых нет на маке: FX до точки заморозки и айтемы трека заменить стемом с nb
for _, z in ipairs(P.freeze) do
  local tr = reaper.GetTrack(0, z.index)
  for f = z.point, 0, -1 do reaper.TrackFX_Delete(tr, f) end
  for k = reaper.CountTrackMediaItems(tr) - 1, 0, -1 do reaper.DeleteTrackMediaItem(tr, reaper.GetTrackMediaItem(tr, k)) end
  local src = reaper.PCM_Source_CreateFromFile(z.wav)
  local n = src and reaper.GetMediaSourceLength(src) or 0
  if n <= 0 then error("стем не открылся: " .. z.wav) end
  local it = reaper.AddMediaItemToTrack(tr)
  reaper.SetMediaItemTake_Source(reaper.AddTakeToMediaItem(it), src)
  -- стем отрендерен с хвостом: длиннее проекта он удлинил бы весь рендер
  reaper.SetMediaItemInfo_Value(it, "D_LENGTH", math.min(n, len))
  for _, k in ipairs({"D_FADEINLEN", "D_FADEOUTLEN", "D_FADEINLEN_AUTO", "D_FADEOUTLEN_AUTO", "B_LOOPSRC"}) do
    reaper.SetMediaItemInfo_Value(it, k, 0)
  end
end

-- стемы берут правки отсюда: stems.lua (режим before) сам их не ставит, render.lua ставит сам
if A.mode == "before" then temp_apply(A) end

-- сэмплы ReaSamplOmatic5000 лежат по путям nb; потом - всё, чего REAPER не нашёл (в CLI он об этом молчит)
for i = -1, reaper.CountTracks(0) - 1 do
  local tr = i < 0 and reaper.GetMasterTrack(0) or reaper.GetTrack(0, i)
  local _, tn = reaper.GetTrackName(tr)
  if (i < 0 or P.sounding[i]) and reaper.GetMediaTrackInfo_Value(tr, "I_FXEN") ~= 0 then
    for f = 0, reaper.TrackFX_GetCount(tr) - 1 do
      if reaper.TrackFX_GetEnabled(tr, f) then
        local _, name = reaper.TrackFX_GetFXName(tr, f, "")
        local _, ident = reaper.TrackFX_GetNamedConfigParm(tr, f, "fx_ident")
        if (ident or "") == "" then error("нет на маке: " .. tn .. " / " .. name) end
        local ok, file = reaper.TrackFX_GetNamedConfigParm(tr, f, "FILE0")
        if ok and file ~= "" then
          local m = P.files[file] or file
          if not reaper.file_exists(m) then error("нет сэмпла на маке: " .. tn .. " / " .. file) end
          if m ~= file then
            reaper.TrackFX_SetNamedConfigParm(tr, f, "FILE0", m)
            reaper.TrackFX_SetNamedConfigParm(tr, f, "DONE", "")
          end
        end
      end
    end
  end
  if i >= 0 and P.sounding[i] then
    for k = 0, reaper.CountTrackMediaItems(tr) - 1 do
      local take = reaper.GetActiveTake(reaper.GetTrackMediaItem(tr, k))
      if take and not reaper.TakeIsMIDI(take) then
        local file = reaper.GetMediaSourceFileName(reaper.GetMediaItemTake_Source(take), "")
        if file ~= "" and not reaper.file_exists(file) then error("нет медиафайла: " .. tn .. " / " .. file) end
      end
    end
  end
end

reaper.RecursiveCreateDirectory(P.out, 0)
reaper.GetSetProjectInfo_String(0, "RENDER_FILE", P.out, true)
reaper.GetSetProjectInfo_String(0, "RENDER_PATTERN", "mix", true)
reaper.Main_SaveProject(0, false) -- render.lua и stems.lua ждут сохранённый проект; это копия на выброс
