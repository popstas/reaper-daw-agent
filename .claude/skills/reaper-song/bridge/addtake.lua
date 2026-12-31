-- Тело addtake.sh: A = {track, ref, vol, tmp, stamp}. Файл %USERPROFILE%\<tmp> копируется в Media проекта и ставится на трек
-- A.track айтемом, совпадающим с первым айтемом A.ref. Прежний файл трека остаётся в Media.
if reaper.IsProjectDirty(0) == 1 then error("в проекте несохранённые правки, сначала сохранить") end
local _, path = reaper.EnumProjects(-1); out("project", path)
local it0 = reaper.GetTrackMediaItem(track(A.ref), 0)
local tk0 = it0 and reaper.GetActiveTake(it0)
if not tk0 then error("нет айтема на " .. A.ref) end
if not A.timeline and reaper.CountTrackMediaItems(track(A.ref)) > 1 then error(A.ref .. ": несколько айтемов, нужны timeline.py и --timeline") end
local dest = path:match("^(.*)\\") .. "\\Media\\" .. A.track .. "-" .. A.stamp .. ".wav"
local f = assert(io.open(os.getenv("USERPROFILE") .. "\\" .. A.tmp, "rb")); local data = f:read("a"); f:close()
f = assert(io.open(dest, "wb")); f:write(data); f:close()
reaper.Main_OnCommand(40101, 0)
reaper.Undo_BeginBlock()
local ok, err = pcall(function()
  local has, tr = pcall(track, A.track)
  if not has then
    local n = reaper.CountTracks(0)
    reaper.InsertTrackAtIndex(n, true); tr = reaper.GetTrack(0, n)
    reaper.GetSetMediaTrackInfo_String(tr, "P_NAME", A.track, true)
    reaper.SetMediaTrackInfo_Value(tr, "D_VOL", 10 ^ (A.vol / 20))
  end
  for k = reaper.CountTrackMediaItems(tr) - 1, 0, -1 do reaper.DeleteTrackMediaItem(tr, reaper.GetTrackMediaItem(tr, k)) end
  local it = reaper.AddMediaItemToTrack(tr); local tk = reaper.AddTakeToMediaItem(it)
  local src = reaper.PCM_Source_CreateFromFile(dest); if not src then error("не читается " .. dest) end
  reaper.SetMediaItemTake_Source(tk, src)
  reaper.GetSetMediaItemTakeInfo_String(tk, "P_NAME", A.track, true)
  if A.timeline then
    reaper.SetMediaItemInfo_Value(it, "D_POSITION", 0)
    reaper.SetMediaItemInfo_Value(it, "D_LENGTH", (reaper.GetMediaSourceLength(src)))
  else
    for _, k in ipairs({"D_POSITION", "D_LENGTH", "D_FADEINLEN", "D_FADEOUTLEN"}) do reaper.SetMediaItemInfo_Value(it, k, reaper.GetMediaItemInfo_Value(it0, k)) end
    reaper.SetMediaItemTakeInfo_Value(tk, "D_STARTOFFS", reaper.GetMediaItemTakeInfo_Value(tk0, "D_STARTOFFS"))
  end
  out("item", A.track, dest, string.format("%.2f+%.2f", reaper.GetMediaItemInfo_Value(it, "D_POSITION"), reaper.GetMediaItemInfo_Value(it, "D_LENGTH")), "каналов", reaper.GetMediaSourceNumChannels(src))
end)
reaper.Undo_EndBlock("reaper-song addtake", -1)
if not ok then
  if reaper.Undo_CanUndo2(0) == "reaper-song addtake" then reaper.Undo_DoUndo2(0) end
  error("не применено: " .. tostring(err))
end
reaper.UpdateArrange(); reaper.Main_SaveProject(0, false)
out("saved, dirty", reaper.IsProjectDirty(0))
