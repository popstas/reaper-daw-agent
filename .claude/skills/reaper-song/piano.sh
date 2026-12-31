#!/usr/bin/env bash
# Партия piano.py (notes.tsv) в живую сессию REAPER: MIDI-трек с VSTi, сохранение.
#   bash piano.sh "<часть имени>.rpp" notes.tsv [--track piano] [--fx "VSTi: 4Front Piano Module (4Front)"] [--ref guitar] [--vol -12]
# Время нот - время файла дубля трека --ref: сдвиг после обрезки (trim.sh) учитывается. Повторный вызов заменяет ноты,
# цепочку и фейдер трека не трогает (--fx и --vol действуют только при создании).
# --fx bass - бас из сэмплов bass_samples.py в ReaSamplOmatic5000; сэмплы кладутся на nb в %APPDATA%\REAPER\Data\reaper-song\bass.
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
PROJ=${1:?часть имени проекта}; TSV=${2:?notes.tsv}; shift 2
track=piano fx='VSTi: 4Front Piano Module (4Front)' ref=guitar vol=-12
while [ $# -gt 0 ]; do
  case $1 in
    --track) track=$2;; --fx) fx=$2;; --ref) ref=$2;; --vol) vol=$2;;
    *) echo "неизвестная опция $1" >&2; exit 1;;
  esac; shift 2
done
q() { printf '[==[%s]==]' "$1"; }
zones=''
if [ "$fx" = bass ]; then
  . "$DIR/env.sh"; rel='AppData/Roaming/REAPER/Data/reaper-song/bass'
  base=$(ssh "$HOST" "powershell -NoProfile -Command \"New-Item -ItemType Directory -Force \$HOME/$rel | ForEach-Object FullName\"" | tr -d '\r' | tail -1)
  if ! ssh "$HOST" "dir /b \"${base}\"" | grep -q bass_46.wav; then
    smp=$(mktemp -d); uv run -q "$DIR/bass_samples.py" "$smp" >&2; scp -q "$smp"/bass_*.wav "$HOST:$rel/"; rm -r "$smp"
  fi
  for n in 28 31 34 37 40 43 46; do zones+="{$(q "$base\\bass_$n.wav"),$n,$((n + 2))},"; done
fi
lua=$(mktemp); trap 'rm -f "$lua"' EXIT
{ echo "local A = {proj = $(q "$PROJ"), track = $(q "$track"), fx = $(q "$fx"), ref = $(q "$ref"), vol = $vol, ${zones:+zones = {$zones\}, }notes = {"
  awk -F'\t' '{printf "{%s,%s,%s,%s},\n",$1,$2,$3,$4}' "$TSV"
  echo "}}"; cat "$DIR/bridge/select.lua" "$DIR/bridge/piano.lua"; } > "$lua"
bash "$DIR/bridge/bridge.sh" -t 60 "$lua"
