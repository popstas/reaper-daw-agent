#!/usr/bin/env bash
# Партия piano.py (notes.tsv) в живую сессию REAPER: MIDI-трек с VSTi, сохранение.
#   bash piano.sh "<часть имени>.rpp" notes.tsv [--track piano] [--fx "VSTi: 4Front Piano Module (4Front)"] [--ref guitar] [--vol -12]
# Время нот - время файла дубля трека --ref: сдвиг после обрезки (trim.sh) учитывается. Повторный вызов заменяет ноты,
# цепочку и фейдер трека не трогает (--fx и --vol действуют только при создании).
# --timeline - время нот от начала проекта (wav из timeline.py): для песни со врезками, где у --ref несколько айтемов.
# --fx bass | organ-soft | organ-bright - свои сэмплы (bass_samples.py, organ_samples.py) в ReaSamplOmatic5000 с обработкой;
# сэмплы кладутся на nb сами, в %APPDATA%\REAPER\Data\reaper-song.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
PROJ=${1:?часть имени проекта}; TSV=${2:?notes.tsv}; shift 2
track=piano fx='VSTi: 4Front Piano Module (4Front)' ref=guitar vol=-12 tl=false
while [ $# -gt 0 ]; do
  case $1 in
    --timeline) tl=true; shift; continue;;
    --track) track=$2;; --fx) fx=$2;; --ref) ref=$2;; --vol) vol=$2;;
    *) echo "неизвестная опция $1" >&2; exit 1;;
  esac; shift 2
done
q() { printf '[==[%s]==]' "$1"; }
zones='' chain=''
case $fx in
  bass) gen=(bass_samples.py) pre=bass nums='28 31 34 37 40 43 46' chain='{"sstillwell/hpflpf", 40, 4000, 0}, {"sstillwell/1175", -16, 5, 2}';;
  organ-soft) gen=(organ_samples.py soft) pre=organ_soft nums='57 60 63 66 69 72 75 78 81' chain='{"sstillwell/hpflpf", 150, 5000, 0}';;
  organ-bright) gen=(organ_samples.py bright) pre=organ_bright nums='57 60 63 66 69 72 75 78 81' chain='{"sstillwell/hpflpf", 180, 6500, 0}';;
esac
if [ -n "$chain" ]; then
  . "$DIR/env.sh"; rel="AppData/Roaming/REAPER/Data/reaper-song/${pre%%_*}"
  base=$(ssh "$HOST" "powershell -NoProfile -Command \"New-Item -ItemType Directory -Force \$HOME/$rel | ForEach-Object FullName\"" | tr -d '\r' | tail -1)
  if ! ssh "$HOST" "dir /b \"${base}\"" | grep -q "${pre}_${nums##* }.wav"; then
    smp=$(mktemp -d); uv run -q "$DIR/${gen[0]}" "$smp" "${gen[@]:1}" >&2; scp -q "$smp/${pre}"_*.wav "$HOST:$rel/"; rm -r "$smp"
  fi
  for n in $nums; do zones+="{$(q "$base\\${pre}_$n.wav"),$n,$((n + 2))},"; done
fi
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
{ echo "local A = {proj = $(q "$PROJ"), track = $(q "$track"), fx = $(q "$fx"), ref = $(q "$ref"), vol = $vol, timeline = $tl, ${zones:+zones = {$zones\}, chain = {$chain\}, }notes = {"
  awk -F'\t' '{printf "{%s,%s,%s,%s},\n",$1,$2,$3,$4}' "$TSV"
  echo "}}"; cat "$DIR/bridge/select.lua" "$DIR/bridge/piano.lua"; } > "$lua"
bash "$DIR/bridge/bridge.sh" -t 60 "$lua"
