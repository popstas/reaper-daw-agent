#!/usr/bin/env bash
# Готовый wav (backvocal.py) в живую сессию REAPER отдельной дорожкой, сохранение.
#   bash addtake.sh "<часть имени>.rpp" back.wav --track back [--ref mic] [--vol -12]
# Время wav - время файла дубля трека --ref: айтем получает его позицию, начало и длину. Файл кладётся в Media проекта под именем
# трека; повторный вызов заменяет звук, цепочку и фейдер не трогает (--vol действует только при создании).
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd); . "$DIR/env.sh"
PROJ=${1:?часть имени проекта}; WAV=${2:?wav}; shift 2
track=back ref=mic vol=-12
while [ $# -gt 0 ]; do
  case $1 in
    --track) track=$2;; --ref) ref=$2;; --vol) vol=$2;;
    *) echo "неизвестная опция $1" >&2; exit 1;;
  esac; shift 2
done
q() { printf '[==[%s]==]' "$1"; }
tmp="reaper-take-$$.wav"
scp -q "$WAV" "$HOST:$tmp"
lua=$(mktemp); trap 'rm -f "$lua"; ssh "$HOST" "del $tmp" >/dev/null 2>&1 || true' EXIT
{ echo "local A = {proj = $(q "$PROJ"), track = $(q "$track"), ref = $(q "$ref"), vol = $vol, tmp = $(q "$tmp"), stamp = $(q "$(date +%y%m%d_%H%M%S)")}"
  cat "$DIR/bridge/select.lua" "$DIR/bridge/addtake.lua"; } > "$lua"
bash "$DIR/bridge/bridge.sh" -t 90 "$lua"
